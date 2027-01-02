"""Slides as a strip of film in the long cassette: holder and the black gap are cut off, also with a bit of the next picture."""
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import imaging as I

H, W = 1700, 2500


def picture(seed, h, w):
    rng = np.random.default_rng(seed)
    return cv2.resize(rng.integers(2500, 52000, (7, 10, 3)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC).clip(2000, 60000)


def strip(side, top, neighbour, noise, turn=0.0):
    """side: where the gap ends, top: the holder and the black edge of the film, neighbour: width of the next picture."""
    light = picture(1, H, W)
    light[:top] = light[H - top:] = 90
    light[:, :side] = 250
    if neighbour:
        light[top:H - top, :neighbour] = picture(2, H - 2 * top, neighbour)
    if turn:
        light = cv2.warpAffine(light, cv2.getRotationMatrix2D((W / 2, H / 2), turn, 1), (W, H), borderValue=(90, 90, 90))
    rng = np.random.default_rng(3)
    light += rng.normal(0, noise, light.shape)
    ir = np.full((H, W), 30000, np.float32) * (1 + rng.normal(0, .008, (H, W)))
    ir[:top // 2] = ir[H - top // 2:] = 400      # the holder is dark here too, the film is not
    clip = lambda a: np.clip(a, 0, 65535).astype(np.uint16)
    return SimpleNamespace(rgb=clip(light), ir=clip(ir), dpi=1800)


for name, side, top, neighbour, noise, turn in (("gap", 60, 50, 0, 60, 0), ("next picture", 190, 50, 90, 60, 0),
                                                ("noisy", 60, 50, 0, 300, 0), ("crooked", 60, 50, 0, 60, 0.4)):
    done = I.develop_both(strip(side, top, neighbour, noise, turn), False)
    (y, x), p = done.at, done.picture
    bright = p.max(axis=2)
    edges = [round(float((e < 25).mean()), 3) for e in (bright[:3], bright[-3:], bright[:, :3], bright[:, -3:])]
    print(f"{name:13} cut {y, x}, size {p.shape[1]} x {p.shape[0]}, black along the edges {edges}")
    assert side <= x <= side + 60 or turn, done.at
    assert top <= y <= top + 50 or turn, done.at
    assert p.shape[1] > W - side - 120 and p.shape[0] > H - 2 * top - 120, p.shape
    assert max(edges) < (0.05 if not turn else 0.6), edges
print("ok")
