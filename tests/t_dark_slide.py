"""A dark slide with a noisy scan: the mount is cut off and black is black. A night sky is not cut."""
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import imaging as I

H, W, TOP, LEFT = 1700, 2500, 68, 32
rng = np.random.default_rng(1)


def scan(black, mount, noise, sky=False):
    light = np.full((H, W, 3), black, np.float32)
    light[700:1300, 600:1900] = (22000, 17000, 15000)
    light[800:900, 900:1000] = 58000
    if sky:
        light[:500] = 300
    light[:TOP] = mount
    light[:, :LEFT] = mount
    light += rng.normal(0, noise, light.shape)
    return SimpleNamespace(rgb=np.clip(light, 0, 65535).astype(np.uint16), ir=None, dpi=1800)


dark = I.develop_both(scan(5000, 800, 1900), False)
y, x = dark.at
assert TOP <= y <= TOP + 40 and LEFT <= x <= LEFT + 40, dark.at
corner = cv2.blur(dark.picture, (15, 15))[50:400, 50:400]
print("noisy dark slide: cut", dark.at, "black", corner.mean().round(1))
assert corner.mean() < 45
clean = I.develop_both(scan(5000, 300, 60), False)
assert TOP <= clean.at[0] <= TOP + 40 and LEFT <= clean.at[1] <= LEFT + 40, clean.at
night = I.find_frame(scan(5000, 300, 60, sky=True).rgb, False)
assert night[0] == 0 and night[2] >= LEFT, night
print("clean slide", clean.at, "night sky", night, "ok")
