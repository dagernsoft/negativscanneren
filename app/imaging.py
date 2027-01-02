# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns raw scanner values into finished pictures, and saves them."""
import logging
import os
import re
import zipfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
from PIL import Image

log = logging.getLogger("negativscanneren")
DARK = 1000        # raw values below this are the film holder or slide mount
MAX_TRIM = 0.12    # never cut more than this from one side
MAX_DUST = 0.06    # if "dust" covers more than this, it is not dust
MAX_SCRATCHES = 20     # more lines than this in one picture are part of the picture
MAX_SPECKS = 500       # the same for specks found by eye, such as glitter on water


def blocks(rgb):
    """The inner part of the scan as averages of 8 x 8 pixels, without the noise of single pixels."""
    h, w, _ = rgb.shape
    inner = rgb[h // 12 : h - h // 12, w // 12 : w - w // 12]
    return cv2.resize(inner, (max(1, inner.shape[1] // 8), max(1, inner.shape[0] // 8)), interpolation=cv2.INTER_AREA)


def find_frame(rgb, negative):
    """Return (top, bottom, left, right) without the dark holder edges."""
    h, w, _ = rgb.shape
    if negative:
        dark = rgb.max(axis=2) < DARK
    else:
        # Single pixels can be very noisy in a dark slide, so look at averages. The mount
        # is also much darker than the darkest parts of the picture itself.
        level = cv2.blur(rgb, (9, 9)).max(axis=2)
        dark = level < max(DARK, 0.5 * float(np.percentile(blocks(rgb).max(axis=-1), 1)))
    # A night picture on a slide can be nearly black, so be stricter there.
    share = 0.9 if negative else 0.995
    margin = max(4, w // 400)

    def edge(lines):
        limit = int(len(lines) * MAX_TRIM)
        hits = np.flatnonzero(lines[:limit] >= share)
        if not negative and len(hits) == limit:     # no mount is this wide, so it is a night sky
            return 0
        return int(hits[-1]) + 1 + margin if len(hits) else 0

    middle_rows = dark[h // 5 : h - h // 5].mean(axis=0)
    middle_cols = dark[:, w // 5 : w - w // 5].mean(axis=1)
    return (edge(middle_cols), h - edge(middle_cols[::-1]),
            edge(middle_rows), w - edge(middle_rows[::-1]))


def to_picture(rgb, negative, whole=None):
    """Convert linear 16-bit film values to a normal 8-bit picture.

    With whole, that scan is converted instead, with the light and colours that suit rgb.
    """
    h, w, _ = rgb.shape
    inner = rgb[h // 12 : h - h // 12 : 4, w // 12 : w - w // 12 : 4]
    values = np.maximum(np.arange(65536, dtype=np.float32), 1) / 65535
    curve = -np.log10(values) if negative else values
    lo, hi = np.percentile(curve[inner].reshape(-1, 3), (0.3 if negative else 1, 99.7), axis=0)
    gamma = 1.0
    if not negative:
        # Noise goes far below the real black, and would leave a grey haze over a dark slide.
        lo = np.percentile(blocks(rgb).reshape(-1, 3), 1, axis=0) / 65535
        # Old slides have often turned red and dark. Make the lightest parts neutral,
        # but never by more than a certain amount, so that a sunset stays a sunset.
        hi = np.maximum(hi, hi.max() * 0.55)
        middle = np.median(np.clip((curve[inner] - lo) / (hi - lo + 1e-6), 0, 1).mean(axis=-1)) ** (1 / 2.2)
        gamma = float(np.clip(np.log(0.42) / np.log(np.clip(middle, 0.02, 0.98)), 0.8, 1.0)) / 2.2
    rgb = rgb if whole is None else whole
    out = np.empty(rgb.shape, np.uint8)
    for c in range(3):
        table = np.clip((curve - lo[c]) / max(hi[c] - lo[c], 1e-4), 0, 1) ** gamma
        out[..., c] = (table * 255 + 0.5).astype(np.uint8)[rgb[..., c]]
    return out


def trim_edges(picture):
    """Return (top, bottom, left, right) inside the uneven strips along the edges.

    The holder shows up as white or pink, and the gap between two pictures as black.
    Inside the picture almost nothing is that white, because white is set from the
    brightest parts of the picture itself.
    """
    h, w, _ = picture.shape
    white = (picture >= 253).sum(axis=2) >= 2
    black = picture.max(axis=2) <= 14
    margin = round(w * 0.006)

    def edge(white_part, black_part):
        limit = round(w * 0.04)
        if white_part[:margin].max() < 0.5:     # no holder here, just a bright sky or snow
            white_part = np.zeros_like(white_part)
        found = np.flatnonzero((white_part[:limit] >= 0.05) | (black_part[:limit] >= 0.6))
        end = 0
        for i in found:
            if i > end + margin:    # separate from the edge, so it belongs to the picture
                break
            end = i + 1
        return int(end) + margin

    # Look at the middle of each edge, so the corners do not disturb the others.
    rows, cols = np.s_[h // 10 : h - h // 10], np.s_[w // 10 : w - w // 10]
    wr, br = white[:, cols].mean(axis=1), black[:, cols].mean(axis=1)
    wc, bc = white[rows].mean(axis=0), black[rows].mean(axis=0)
    return edge(wr, br), h - edge(wr[::-1], br[::-1]), edge(wc, bc), w - edge(wc[::-1], bc[::-1])


def is_black_and_white(picture, rgb, negative):
    """True for black-and-white film, which should come out in pure greys."""
    h, w, _ = rgb.shape
    area = np.s_[h // 12 : h - h // 12, w // 12 : w - w // 12]
    # Average small blocks, so that film grain is not mistaken for colour.
    size = (max(1, w // 16), max(1, h // 16))
    small = cv2.resize(picture[area], size, interpolation=cv2.INTER_AREA).astype(np.int16)
    colour = np.percentile(small.max(axis=2) - small.min(axis=2), 98)
    if colour > 24:
        return False
    if not negative:
        return True
    # Colour negatives have an orange base, black-and-white ones do not.
    red, _, blue = np.median(rgb[area][::8, ::8].reshape(-1, 3), axis=0)
    return red < 1.5 * max(blue, 1)


def is_silver_film(rgb, ir):
    """True when the picture itself blocks infrared light, as on black-and-white film."""
    h, w = ir.shape
    size = (max(1, w // 24), max(1, h // 24))
    light = np.log(cv2.resize(rgb[..., 1], size, interpolation=cv2.INTER_AREA).ravel() + 50.0)
    infra = np.log(cv2.resize(ir, size, interpolation=cv2.INTER_AREA).ravel() + 50.0)
    if light.std() < 0.02 or infra.std() == 0:
        return False
    same = float(np.corrcoef(light, infra)[0, 1])
    strength = same * float(infra.std() / light.std())
    log.info("Infrared follows the picture: %.2f, strength %.2f", same, strength)
    return same > 0.8 and strength > 0.4


def white_specks(picture):
    """Find small white specks in calm areas. On a negative, dust always turns out white."""
    grey = picture.min(axis=2)
    normal = cv2.medianBlur(grey, 11)
    above = cv2.subtract(grey, normal)
    unrest = cv2.medianBlur(cv2.absdiff(grey, normal), 25)
    specks = ((above > 24) & (above > 5 * unrest.astype(np.int16)) & (unrest <= 9)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(specks, connectivity=8)
    # Larger bright spots can be real, such as the light reflected in an eye.
    most = 5 * max(1, picture.shape[1] / 2560)
    small = (stats[:, cv2.CC_STAT_WIDTH] <= most) & (stats[:, cv2.CC_STAT_HEIGHT] <= most)
    small[0] = False
    return small[labels].astype(np.uint8)


def along_film(image):
    """How much brighter than its surroundings is a thin line here, running along the film?"""
    best = np.full(image.shape, -1e9, np.float32)
    y, x = np.mgrid[-14:15, -30:31].astype(np.float32)
    for angle in np.deg2rad(np.arange(-12, 13, 2)):
        away = np.abs(y * np.cos(angle) - x * np.sin(angle))
        on, beside = (away <= 1).astype(np.float32), ((away > 3) & (away <= 6)).astype(np.float32)
        best = np.maximum(best, cv2.filter2D(image, -1, on / on.sum() - beside / beside.sum()))
    return best


def long_scratches(picture):
    """Find thin white scratches that run far along the film, on a black-and-white negative.

    Pictures full of straight lines are left alone, because there real lines look the same.
    """
    h, w = picture.shape[:2]
    if w > 3600:        # extra large scan: search at half size
        found = long_scratches(cv2.resize(picture, (w // 2, h // 2), interpolation=cv2.INTER_AREA))
        return cv2.resize(found, (w, h), interpolation=cv2.INTER_NEAREST)
    grey = picture.min(axis=2)
    # Limit each pixel, so that a few bright grains do not look like a line.
    above = np.clip(grey.astype(np.float32) - cv2.medianBlur(grey, 11), -20, 20)
    unrest = cv2.blur(np.abs(above), (31, 31))
    best = along_film(above)
    ridge = (best > 3) & (best > 0.8 * (unrest + 1.5)) & (best >= cv2.dilate(best, np.ones((7, 1), np.uint8)))
    ridge = ridge.astype(np.uint8)
    wide = cv2.dilate(ridge, np.ones((5, 1), np.uint8))
    lines = cv2.HoughLinesP(ridge, 1, np.pi / 720, 70, minLineLength=260, maxLineGap=90)
    near, count = np.zeros((h, w), np.uint8), 0
    for x1, y1, x2, y2 in ([] if lines is None else lines.reshape(-1, 4).tolist()):
        if abs(y2 - y1) > 0.25 * abs(x2 - x1):
            continue
        steps = abs(x2 - x1) + 1
        along = wide[np.linspace(y1, y2, steps).round().astype(int), np.linspace(x1, x2, steps).round().astype(int)]
        if along.mean() >= 0.45:
            count += 1
            cv2.line(near, (x1, y1), (x2, y2), 1, 7)
    log.info("Long scratches: %d%s", count, ", too many to be scratches" if count > MAX_SCRATCHES else "")
    if count > MAX_SCRATCHES:
        return np.zeros((h, w), np.uint8)
    return ((near > 0) & (cv2.GaussianBlur(above, (0, 0), sigmaX=5, sigmaY=0.8) > 2)).astype(np.uint8)


def thin_line(image):
    """How much brighter than both its sides is a short thin line here, in any direction?"""
    best = np.full(image.shape, -1e9, np.float32)
    y, x = np.mgrid[-11:12, -11:12].astype(np.float32)
    for angle in np.deg2rad(np.arange(0, 180, 15)):
        away, near = y * np.cos(angle) - x * np.sin(angle), np.abs(x * np.cos(angle) + y * np.sin(angle)) <= 7
        parts = ((np.abs(away) <= 0.8) & near, (away > 2.5) & (away <= 5.5) & near, (away < -2.5) & (away >= -5.5) & near)
        on, one, other = (cv2.filter2D(image, -1, (part / part.sum()).astype(np.float32)) for part in parts)
        best = np.maximum(best, on - np.maximum(one, other))
    return best


def dust_by_eye(picture):
    """Find white dust and short hairs on a black-and-white negative, where infrared cannot help.

    In lively parts, such as hair and cloth, only specks unlike anything near them are taken. A bright dot in
    a small dark spot is the light reflected in an eye, and is left alone.
    """
    h, w = picture.shape[:2]
    if w > 3600:        # extra large scan: search at half size
        found = dust_by_eye(cv2.resize(picture, (w // 2, h // 2), interpolation=cv2.INTER_AREA))
        return cv2.resize(found, (w, h), interpolation=cv2.INTER_NEAREST)
    grey = picture.min(axis=2)
    normal, values = cv2.medianBlur(grey, 21), grey.astype(np.float32)
    soft = cv2.GaussianBlur(values, (0, 0), 0.7)
    above = soft - normal
    grain = cv2.medianBlur(np.clip(np.abs(above) * 8, 0, 255).astype(np.uint8), 41) / 8 * 1.48 + 0.5
    line = thin_line(np.clip(values - normal, -60, 60))

    # Where is the picture itself full of detail?
    small = cv2.resize(cv2.GaussianBlur(values, (0, 0), 1), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    detail = np.abs(small - cv2.GaussianBlur(small, (0, 0), 2.2))
    detail = cv2.medianBlur(np.clip(detail * 16, 0, 255).astype(np.uint8), 31)
    lively = cv2.resize(detail, (w, h)) > 2.2 * max(float(np.percentile(detail, 30)), 1)
    lively = cv2.dilate(lively.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
    if lively.mean() > 0.95:
        return np.zeros((h, w), np.uint8)

    middle, high = np.percentile(line[~lively], (50, 90))
    step = max(float(high - middle), 0.5)
    clear = (above > np.maximum(24, 6 * grain)) | (line > middle + 4.2 * step)
    faint = (above > np.maximum(8, 2.8 * grain)) | ((line > middle + 2.3 * step) & (above > 1.2 * grain))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(faint.astype(np.uint8), connectivity=8)
    area, length = stats[:, cv2.CC_STAT_AREA], np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    in_lively = np.bincount(labels[lively], minlength=count) / area
    maybe = (np.bincount(labels[clear], minlength=count) >= 3) & (area >= 5) & (length <= w * 0.06)
    maybe[0] = False

    dust, found = np.zeros((h, w), np.uint8), 0
    for i in np.flatnonzero(maybe):
        x, y, wide, high = stats[i, :4]
        part = np.s_[max(0, y - 9) : y + high + 9, max(0, x - 9) : x + wide + 9]
        speck = (labels[part] == i).astype(np.uint8)
        close = cv2.dilate(speck, np.ones((5, 5), np.uint8))
        around = soft[part][(cv2.dilate(close, np.ones((9, 9), np.uint8)) > 0) & (close == 0)]
        if len(around) < 10:
            continue
        level, top = float(np.median(around)), float(np.percentile(soft[part][speck > 0], 75))
        contrast, spread = top - level, 1.48 * float(np.median(np.abs(around - level))) + 1
        brightest = float((around < top).mean())
        if in_lively[i] > 0.3:
            good = brightest > 0.995 and length[i] < 26 and contrast > max(28, 4 * spread)
        else:
            good = brightest > 0.96 and contrast > max(13, 2.4 * spread)
        if good:        # where much else stands out as much, this is part of a pattern
            area_near = np.s_[max(0, y - 60) : y + high + 60, max(0, x - 60) : x + wide + 60]
            others = (above[area_near] > 0.5 * contrast) & (labels[area_near] != i)
            if in_lively[i] > 0.3:
                good = float(others.mean()) < 0.002
            else:
                good = float((others & ~lively[area_near]).mean()) < 0.01
        if good and length[i] <= 20:
            cy, cx = y + high // 2, x + wide // 2
            usual = float(np.median(values[max(0, cy - 45) : cy + 46 : 3, max(0, cx - 45) : cx + 46 : 3]))
            good = level >= min((0.85 if in_lively[i] > 0.3 else 0.68) * usual, usual - 18)
        if good:
            dust[part] |= speck
            found += 1
    log.info("Dust found by eye: %d%s", found, ", too much to be dust" if found > MAX_SPECKS else "")
    return dust if found <= MAX_SPECKS else np.zeros((h, w), np.uint8)


def fill(picture, dust, negative, holes=None):
    """Paint over the marked spots from what surrounds them.

    Dust can only make a slide darker and a negative lighter, so a change the other way is
    not a repair but damage, and is left out. Holes in the film are the exception.
    """
    if not dust.any() and (holes is None or not holes.any()):
        return picture
    size = 2 * max(1, round(picture.shape[1] / 1300)) + 1
    round_brush = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    if holes is not None and holes.any():       # a hole includes its whole dark rim
        dust = dust | holes
        _, labels = cv2.connectedComponents(dust, connectivity=8)
        holes = np.isin(labels, np.unique(labels[holes > 0])).astype(np.uint8)
    dust = cv2.dilate(dust, round_brush)
    filled = cv2.inpaint(picture, dust, 3, cv2.INPAINT_NS)
    change = cv2.cvtColor(filled, cv2.COLOR_RGB2GRAY).astype(np.float32) - cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY)
    change = cv2.GaussianBlur(change, (0, 0), 1)
    wrong = change > 0 if negative else change < 0
    if holes is not None:
        wrong &= cv2.dilate(holes, np.ones((9, 9), np.uint8)) == 0
    filled[wrong] = picture[wrong]
    return filled


def dark_specks(picture):
    """Find small dark specks. On a slide, dust always turns out dark."""
    grey = picture.max(axis=2)
    normal = cv2.medianBlur(grey, 11)
    below = cv2.subtract(normal, grey)
    unrest = cv2.medianBlur(cv2.absdiff(grey, normal), 25)
    specks = ((below > 12) & (below > 3 * unrest.astype(np.int16))).astype(np.uint8)
    # Long thin things, such as glasses, lips and stripes, are not specks.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(specks, connectivity=8)
    most = 9 * max(1, picture.shape[1] / 2560)
    small = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT]) <= most
    small[0] = False
    return small[labels].astype(np.uint8)


def shaded_edges(dust):
    """Return (top, bottom, left, right) inside the strips where the mount shades the film.

    There the infrared is dim along the whole edge. That is not dust, and painting over it
    would only smear the picture.
    """
    h, w = dust.shape
    size = max(5, round(w * 0.004))
    solid = cv2.morphologyEx(dust, cv2.MORPH_OPEN, np.ones((size, size), np.uint8), borderValue=0)
    limit = round(w * 0.015)

    def edge(share):
        shaded = np.flatnonzero(share[:limit] >= 0.04)
        # It must begin at the very edge. A little extra takes the blurred part too.
        return int(shaded[-1]) + 1 + size // 2 if len(shaded) and shaded[0] <= size else 0

    rows, cols = solid.mean(axis=1), solid.mean(axis=0)
    return edge(rows), h - edge(rows[::-1]), edge(cols), w - edge(cols[::-1])


def find_holes(dust, picture, negative):
    """Find holes in the film: blank spots with a dark rim that the infrared scan has found."""
    blank = (picture.max(axis=2) < 25) if negative else (picture.min(axis=2) > 215)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(blank.astype(np.uint8), connectivity=8)
    box = np.ones((5, 5), np.uint8)
    holes = np.zeros(blank.shape, np.uint8)
    for i in np.flatnonzero((stats[:, cv2.CC_STAT_AREA] > 60) & (stats[:, cv2.CC_STAT_AREA] < blank.size // 600)):
        if i == 0:
            continue
        x, y, w, h = stats[i, :4]
        part = np.s_[max(0, y - 4) : y + h + 4, max(0, x - 4) : x + w + 4]
        hole = (labels[part] == i).astype(np.uint8)
        rim = (cv2.dilate(hole, box) > 0) & (hole == 0)
        if dust[part][rim].mean() > 0.7:
            holes[part] |= cv2.dilate(hole, box)
    return holes


def infrared_scratches(dip, edge, noise, picture):
    """Find scratches along the film, also where they are too faint to see in single pixels.

    Real lines, such as power lines, are not in the infrared scan and are left alone.
    """
    line = along_film(np.clip(dip, -4 * noise, 4 * noise))
    sample = line[::4, ::4]
    usual = float(np.median(sample))
    calm = 1.48 * float(np.median(np.abs(sample - usual)))
    line -= usual + cv2.blur(edge, (61, 3))
    grey = picture.min(axis=2)
    white = along_film(np.clip(grey.astype(np.float32) - cv2.medianBlur(grey, 11), -20, 20))
    found = (line > 7 * calm) | ((line > 3 * calm) & (white > 3))
    # Keep the middle of each line, a few pixels wide.
    peak = np.maximum(line, 0) + white * calm
    middle = found & (peak >= cv2.dilate(peak, np.ones((9, 1), np.uint8)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        cv2.dilate(middle.astype(np.uint8), np.ones((3, 5), np.uint8)), connectivity=8)
    long = stats[:, cv2.CC_STAT_WIDTH] >= 45
    long[0] = False
    return long[labels]


def infrared_dust(ir, rgb, specks=None, negative=None):
    """Find the spots that block infrared light, which are dust and scratches.

    The colours in the film also block a little of it, slides most of all. That part is
    measured and taken away first, so that dark ties and glasses are not seen as dust.
    specks marks places that look like dust: there, a weaker infrared trace is enough.
    negative is the finished picture, if the film is a negative. Scratches along the film
    are then followed to their faint ends.
    """
    h, w = ir.shape
    size = (w // 4, h // 4)
    light = np.log(rgb.astype(np.float32) + 100)
    infra = np.log(ir.astype(np.float32) + 50)

    # How much does infrared follow each colour, from one small area to the next?
    x = cv2.resize(light, size, interpolation=cv2.INTER_AREA)
    y = cv2.resize(infra, size, interpolation=cv2.INTER_AREA)
    x = (x - cv2.blur(x, (41, 41)))[::2, ::2].reshape(-1, 3).astype(np.float64)
    y = (y - cv2.blur(y, (41, 41)))[::2, ::2].ravel().astype(np.float64)
    use = np.ones(len(y), bool)
    for _ in range(6):      # leave the dust itself out of the measurement
        a = x[use]
        follow = np.linalg.solve(a.T @ a + np.eye(3) * 1e-3 * len(a), a.T @ y[use])
        rest = y - x @ follow
        use = np.abs(rest) < 3 * 1.48 * np.median(np.abs(rest[use])) + 1e-6
    infra -= (light @ follow.astype(np.float32))

    small = cv2.resize(infra, size, interpolation=cv2.INTER_AREA)
    low, high = np.percentile(small, (1, 99.9))
    scale = 250 / max(float(high - low), 1e-3)
    normal = cv2.medianBlur(np.clip((small - low) * scale, 0, 255).astype(np.uint8), 31)
    normal = cv2.resize(normal.astype(np.float32) / scale + low, (w, h), interpolation=cv2.INTER_LINEAR)
    dip = normal - infra
    sample = dip[::4, ::4]
    noise = 1.48 * float(np.median(np.abs(sample - np.median(sample))))
    limit = min(0.12, max(0.04, 5 * noise))

    # At sharp edges the two scans never fit perfectly, so demand more there.
    red = light[..., 0]
    box = np.ones((5, 5), np.uint8)
    edge = (cv2.dilate(red, box) - cv2.erode(red, box)) * float(np.abs(follow).sum())
    dust = dip > limit + edge
    if specks is not None:
        dust |= (specks > 0) & (cv2.dilate(dip, np.ones((3, 3), np.uint8)) > max(0.02, (1.8 if negative is None else 3.5) * noise) + edge / 2)
    # Follow each spot out to its faint parts, so that whole hairs disappear.
    soft = cv2.GaussianBlur(dip, (0, 0), 1.2)
    sample = soft[::4, ::4]
    calm = 1.48 * float(np.median(np.abs(sample - np.median(sample))))
    weak = (dust | (soft > max(0.04, 2.5 * calm) + edge)).astype(np.uint8)
    count, labels = cv2.connectedComponents(weak, connectivity=8)
    strong = np.zeros(count, bool)
    strong[np.unique(labels[dust])] = True
    strong[0] = False
    dust = strong[labels]
    if negative is not None:
        lines = infrared_scratches(dip, edge, noise, negative)
        log.info("Scratches along the film: %.2f%%", lines.mean() * 100)
        dust |= lines
    share = float(dust.mean())
    log.info("Dust: %.2f%% of the picture, noise %.3f, limit %.2f, infrared follows colours %s",
             share * 100, noise, limit, np.round(follow, 3).tolist())
    return dust.astype(np.uint8) if share <= MAX_DUST else np.zeros((h, w), np.uint8)


class Result(NamedTuple):
    picture: np.ndarray     # finished: cropped and cleaned
    original: np.ndarray    # the whole scan, neither cropped nor cleaned
    at: tuple               # (y, x) of the finished picture inside the original
    raw: object = None      # the scan it was made from, for a report. Never mirrored.
    grey: bool = False      # black-and-white film


def develop(scan, negative):
    """Make the finished picture from a scan."""
    return develop_both(scan, negative).picture


def develop_both(scan, negative, clean=None):
    """Make the finished picture, and the original with the same light and colours.

    clean is if dust is removed. If it is not given, that depends on whether there is an infrared scan.
    Light, colours and frame are the same either way.
    """
    clean = scan.ir is not None if clean is None else clean
    top, bottom, left, right = find_frame(scan.rgb, negative)
    original = to_picture(scan.rgb[top:bottom, left:right], negative, scan.rgb)
    picture = original[top:bottom, left:right]
    # Black-and-white film blocks infrared itself, so it cannot be cleaned this way.
    rgb, ir = scan.rgb[top:bottom, left:right], scan.ir
    t, b, l, r = trim_edges(picture)
    picture, rgb = picture[t:b, l:r], rgb[t:b, l:r]
    picture = np.ascontiguousarray(picture)
    y, x = top + t, left + l
    log.info("Frame %s, trimmed %s", (top, bottom, left, right), (t, b, l, r))
    if clean:
        dust = holes = np.zeros(picture.shape[:2], np.uint8)
        if ir is not None:
            ir = ir[top:bottom, left:right][t:b, l:r]
        if ir is not None and not is_silver_film(rgb, ir):
            # On a negative dust turns out white, on a slide dark.
            specks = dark_specks(255 - picture if negative else picture)
            dust |= infrared_dust(ir, rgb, specks, picture if negative else None)
            t, b, l, r = shaded_edges(dust)
            if (t, b, l, r) != (0, *dust.shape[:1], 0, *dust.shape[1:]):
                log.info("Shaded edges cut to %s", (t, b, l, r))
                dust, rgb = dust[t:b, l:r].copy(), rgb[t:b, l:r]
                picture = np.ascontiguousarray(picture[t:b, l:r])
                y, x = y + t, x + l
            holes = find_holes(dust, picture, negative)
        if negative:
            specks = white_specks(picture)
            log.info("White specks: %.3f%%", specks.mean() * 100)
            dust |= specks
            if is_black_and_white(picture, rgb, negative):
                dust |= long_scratches(picture) | dust_by_eye(picture)
        picture = fill(picture, dust, negative, holes)
    grey = is_black_and_white(picture, rgb, negative)
    if grey:
        picture, original = to_grey(picture), to_grey(original)
    return Result(picture, original, (y, x), scan, grey)


def to_grey(picture):
    return cv2.cvtColor(cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)


def unmirror(result):
    """Turn a result from the older scanner the right way round."""
    y, x = result.at
    x = result.original.shape[1] - x - result.picture.shape[1]
    return result._replace(picture=result.picture[:, ::-1].copy(), original=result.original[:, ::-1].copy(), at=(y, x))


def small_grey(picture):
    """A tiny copy, for same_picture."""
    return cv2.resize(cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY), (240, 160), interpolation=cv2.INTER_AREA)


def same_picture(a, b):
    """True if two small_grey copies are of the same frame on the film.

    Real scans of the same frame came out at 0.98 or more. Different photos of the same
    thing, taken right after each other, came out at 0.90 or less.
    """
    if min(a.std(), b.std()) < 2:       # nothing to see
        return False
    try:
        return cv2.findTransformECC(a, b, np.eye(2, 3, dtype=np.float32), cv2.MOTION_EUCLIDEAN,
                                    (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 60, 1e-5), None, 5)[0] > 0.95
    except cv2.error:       # they have nothing in common
        return False


def keep_for_checking(scan, path):
    """Keep the raw infrared data of the latest scan, to find out why dust was missed."""
    h, w = scan.ir.shape
    middle = np.s_[h // 4 : h - h // 4, w // 4 : w - w // 4]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("infrared.png", cv2.imencode(".png", scan.ir)[1].tobytes())
        z.writestr("middle.png", cv2.imencode(".png", scan.rgb[middle][..., ::-1])[1].tobytes())


def adjust(picture, light, turns, mirror=False):
    """Apply Speilvend, Lysere/Mørkere (light steps) and Roter (quarter turns clockwise)."""
    if mirror:
        picture = picture[:, ::-1]
    if light:
        table = (np.linspace(0, 1, 256) ** (0.85 ** light) * 255 + 0.5).astype(np.uint8)
        picture = table[picture]
    return np.ascontiguousarray(np.rot90(picture, -turns))


def new_file(root, negative):
    """Next free name, such as 2026-12-31/Negativ 001.jpg. Never an existing file."""
    folder = Path(root) / date.today().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    kind = "Negativ" if negative else "Lysbilde"
    used = [int(m[1]) for f in folder.iterdir()
            if (m := re.match(rf"{kind} (\d+)", f.name, re.IGNORECASE))]
    return folder / f"{kind} {max(used, default=0) + 1:03d}.jpg"


def try_folder(root):
    """OSError if pictures cannot be saved here. Windows can block that for programs it does not know."""
    Path(root).mkdir(parents=True, exist_ok=True)
    test = Path(root) / "test.tmp"
    test.write_bytes(b"test")
    test.unlink(missing_ok=True)


def save(picture, path, dpi):
    """Write the whole file first, then put it in place, so it is never half-written."""
    temp = path.with_suffix(".tmp")
    Image.fromarray(picture).save(temp, "JPEG", quality=95, subsampling=0, dpi=(dpi, dpi))
    os.replace(temp, path)
