# SPDX-License-Identifier: GPL-3.0-or-later
"""Starts the newest version that works.

Each version has its own folder under "versions". These small files in it tell how it is doing:
  ok     it has started properly before
  tries  how many times it was started without getting that far
  bad    do not use it: it would not start, or someone chose to go back
This file is not changed by the automatic updates, so keep it small.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

VERSIONS = Path(__file__).resolve().parent / "versions"
TRIES = 2


def number(name):
    """"2.10" becomes (2, 10), so that it comes after "2.9". None if it is not a version."""
    return tuple(map(int, name.split("."))) if re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,5}){1,3}", name) else None


def installed(folder=VERSIONS):
    """The folders of all complete versions, newest first."""
    found = [f for f in folder.iterdir() if number(f.name) and (f / "app.py").is_file()]
    return sorted(found, key=lambda f: number(f.name), reverse=True)


def usable(folder=VERSIONS):
    found = installed(folder)
    return [f for f in found if not (f / "bad").exists()] or found[-1:]


def mark(folder, name, text=""):
    try:
        (folder / name).write_text(text, encoding="utf-8")
    except OSError:
        pass


def tries(folder):
    try:
        return int((folder / "tries").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0


def run(folder, last):
    """Start one version. False if it does not work and the next one should be tried."""
    fresh = not (folder / "ok").exists()
    before = tries(folder)
    if fresh and not last:
        if before >= TRIES:         # it hung, or the PC was switched off, every time
            mark(folder, "bad", "hung")
            return False
        mark(folder, "tries", str(before + 1))
    process = subprocess.Popen([sys.executable, "-s", "-E", str(folder / "app.py"), *sys.argv[1:]], cwd=folder)
    if not fresh or last:
        return True
    while process.poll() is None:
        if (folder / "ok").exists():
            return True
        time.sleep(0.2)
    if process.returncode == 0 or (folder / "ok").exists():      # closed in the normal way, or stopped later
        mark(folder, "tries", "0")
        return True
    mark(folder, "bad", f"stopped with {process.returncode}")
    return False


def main():
    versions = usable()
    for folder in versions:
        if run(folder, last=folder is versions[-1]):
            return
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, "Negativscanneren er ikke riktig installert.\n"
                                         "Installer programmet på nytt.", "Negativscanneren", 0x10)


if __name__ == "__main__":
    main()
