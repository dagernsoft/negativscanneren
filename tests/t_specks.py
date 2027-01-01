"""Dust on black-and-white negatives: found in calm parts, and eyes, hair, moles and edges left alone."""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import imaging as I


def scene(scale=1):
    """A wall with an edge, an eye, a mole and a patch of hair, with film grain."""
    p = np.full((1600, 2400), 130, np.float32)
    p[:, 1800:] = 200                                                   # edge
    cv2.circle(p, (600, 500), 30, 35, -1); cv2.circle(p, (606, 494), 4, 240, -1)    # eye with its light
    cv2.circle(p, (900, 500), 5, 70, -1)                                # mole
    rng = np.random.default_rng(1)
    for x in rng.integers(300, 900, 500):                               # hair
        cv2.line(p, (int(x), 900), (int(x + rng.integers(-60, 60)), 1500), float(rng.integers(60, 220)), 2, cv2.LINE_AA)
    p = cv2.GaussianBlur(p, (0, 0), .8)
    clean = p.copy()
    spots = [(1200, 300), (1400, 700), (1500, 1200), (200, 200), (2100, 900)]
    for x, y in spots:
        cv2.circle(p, (x, y), 4, 250, -1)
    hair = np.array([[1100, 1000], [1130, 985], [1170, 1000], [1190, 1040]])
    cv2.polylines(p, [hair], False, 200, 2, cv2.LINE_AA)
    noise = cv2.GaussianBlur(rng.normal(0, 14, p.shape).astype(np.float32), (0, 0), .7)
    done = [np.clip(q + noise, 0, 255).astype(np.uint8) for q in (p, clean)]
    if scale != 1:
        done = [cv2.resize(q, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) for q in done]
    return [cv2.cvtColor(q, cv2.COLOR_GRAY2RGB) for q in done] + [spots, hair]


for scale in (1, 2):
    dusty, clean, spots, hair = scene(scale)
    found = I.dust_by_eye(dusty)
    for x, y in spots:
        assert found[y * scale, x * scale], ("missed", scale, x, y)
    on_hair = np.mean([found[y * scale - 3 : y * scale + 4, x * scale - 3 : x * scale + 4].any() for x, y in hair])
    assert on_hair >= .75, on_hair
    for name, part in dict(eye=np.s_[460:540, 560:640], mole=np.s_[485:515, 885:915], edge=np.s_[:, 1790:1810]).items():
        rows, cols = (slice(s.start and s.start * scale, s.stop and s.stop * scale) for s in part)
        assert not found[rows, cols].any(), (name, scale)
    nothing = I.dust_by_eye(clean)
    assert nothing.mean() < 1e-4, nothing.mean()
    off = np.abs(I.fill(dusty, found, True).astype(int) - clean)[..., 0]
    print("scale", scale, "found", round(float(found.mean()) * 100, 3), "% clean", round(float(nothing.mean()) * 100, 4),
          "% left over", max(int(off[y * scale - 3 : y * scale + 4, x * scale - 3 : x * scale + 4].mean()) for x, y in spots))
for odd in (np.zeros((1600, 2400, 3), np.uint8), np.full((1600, 2400, 3), 255, np.uint8),
            np.random.default_rng(0).integers(0, 255, (1600, 2400, 3), np.uint8)):
    assert I.dust_by_eye(odd).mean() < .001
print("ok")
