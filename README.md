# Negativscanneren

A simple Norwegian Windows app for scanning negatives and slides with a Plustek OpticFilm 8200i.
It shows one step at a time. How to use it: [Les meg.txt](Les%20meg.txt).

Free software under GPL-3.0-or-later. It uses [pyopticfilm](https://github.com/jboneng/pyopticfilm),
PySide6/Qt, OpenCV, NumPy, Pillow, cryptography, certifi and icons from [Lucide](https://lucide.dev).

## What is where
- `app/`: the app. On the PC it is the folder `versions\<version>`.
- `start.py`: starts the newest version that works. The automatic updates do not change it.
- `tools/`: the installer script, the list of Windows packages, and `release.py`, which signs updates.
- `tests/`: tests. They and the tools expect the unpacked app in `/tmp/build`.

## Publishing an update
1. Change `VERSION` in `app/updates.py`.
2. Run `tools/release.py <app folder> <private key> <out folder> "Nytt: ..."`.
3. Make a release with the tag `v<version>`, attach the two files, and mark it as a pre-release.
4. Test it. Then untick "Set as a pre-release" and tick "Set as the latest release".

The app only looks at the latest release, and installs only what is signed with the private key.
That key must never be put in this repository. An update that needs new Python packages must bring
them in its own folder, or be installed by hand.
