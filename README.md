# Negativscanneren

A simple Norwegian Windows app for scanning negatives and slides with a Plustek OpticFilm 8200i.
It shows one step at a time. How to use it: [Les meg.txt](Les%20meg.txt).

Free software under GPL-3.0-or-later. It uses [pyopticfilm](https://github.com/jboneng/pyopticfilm),
PySide6/Qt, OpenCV, NumPy, Pillow, cryptography, certifi and icons from [Lucide](https://lucide.dev).

## What is where
- `app/`: the app. On the PC it is the folder `versions\<version>`.
- `start.py`: starts the newest version that works. The automatic updates do not change it.
- `tools/`: the installer script, the list of Windows packages, and `release.py`, which signs updates.
- `update/`: the version that the app downloads.
- `tests/`: tests. They and the tools expect the unpacked app in `/tmp/build`.

## Publishing an update
The app reads `update/` on the `main` branch, so **everything that is merged there reaches the users**.

1. On a new branch, change `VERSION` in `app/updates.py`.
2. If he should be told about something new, add it to `SCREENS` in `app/tour.py` with the new version
   number. The app then points at it the first time that screen is opened after the update. Give the
   step «Programmet er oppdatert» the same number if there is something new on the front page.
3. Run `tools/release.py app <private key> <out folder> "Nytt: ..."`, and put the two files in `update/`.
4. Test it, and merge the branch into `main`. The app finds it a few minutes later.

The app installs only what is newer and signed with the private key. That key must never be put in
this repository. An update that needs new Python packages must bring them in its own folder, or be
installed by hand.
