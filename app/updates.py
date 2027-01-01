# SPDX-License-Identifier: GPL-3.0-or-later
"""Automatic updates: finds, downloads, checks and installs new versions.

An update is a zip file with a new copy of this folder. A small text file tells which version
it is, and has the checksum of the zip file. That text is signed with a key that is not on the
web site, so nobody can send out an update just by getting into the web site.
"""
import base64
import hashlib
import io
import json
import logging
import os
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger("negativscanneren")
VERSION = "2.2"
SITE = "https://github.com/dagernsoft/negativscanneren/releases/"
# More than one key can be listed, so that a key can be replaced by an update.
KEYS = ("PltBfDEG6nzr2Rae//5l9bSkPnmSSGaPI6Cx4xARCBI=",)
HERE = Path(__file__).resolve().parent
LARGEST = 300_000_000       # bytes


def launcher():
    """start.py, two folders up. None when the app is run from the source code."""
    path = HERE.parent.parent / "start.py"
    return path if HERE.parent.name == "versions" and path.is_file() else None


def number(name):
    return tuple(map(int, name.split(".")))


def open_signed(data):
    """The description of an update, as a dict. ValueError if it is not signed with our key."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        outer = json.loads(data)
        text = outer["update"].encode()
        signature = base64.b64decode(outer["signature"], validate=True)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ValueError("not an update") from e
    for key in KEYS:
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(signature, text)
            break
        except InvalidSignature:
            continue
    else:
        raise ValueError("wrong signature")
    update = json.loads(text)
    if update["app"] != "negativscanneren":
        raise ValueError("another program")
    number(update["version"])       # ValueError if it is not a version
    return update


def check_zip(data, update):
    if len(data) != update["size"] or hashlib.sha256(data).hexdigest() != update["sha256"]:
        raise ValueError("the zip file does not match")


def wanted(update, versions=HERE.parent):
    """Newer than this version, and not one that failed here before."""
    return number(update["version"]) > number(VERSION) and not (versions / update["version"] / "bad").exists()


def download(url, limit):
    import certifi

    context = ssl.create_default_context()          # what Windows trusts
    context.load_verify_locations(certifi.where())  # Windows may not have fetched all of it yet
    request = urllib.request.Request(url, headers={"User-Agent": "Negativscanneren"})
    with urllib.request.urlopen(request, timeout=30, context=context) as answer:
        data = answer.read(limit + 1)
    if len(data) > limit:
        raise ValueError("too large")
    return data


def look(folder, get=download):
    """Look for a new version, and download it. True if a new one is ready for the next start."""
    description = get(SITE + "latest/download/oppdatering.json", 100_000)
    update = open_signed(description)
    if not wanted(update):
        log.info("Updates: %s is the newest", update["version"])
        return False
    old = ready(folder)
    if old and old["version"] == update["version"]:
        return False
    size = min(int(update["size"]), LARGEST)
    data = get(f"{SITE}download/v{update['version']}/{zip_name(update['version'])}", size)
    check_zip(data, update)
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in (("ny.zip", data), ("ny.json", description)):
        part = folder / (name + ".part")
        part.write_bytes(content)
        os.replace(part, folder / name)
    log.info("Updates: %s is downloaded", update["version"])
    return True


def look_later(folder, wait=8):
    """Look for a new version in the background, when the app has started."""
    def work():
        time.sleep(wait)
        try:
            look(folder)
        except Exception as e:      # no internet, for example. Try again next time.
            log.warning("Updates: %s: %s", type(e).__name__, e)

    threading.Thread(target=work, daemon=True, name="updates").start()


def zip_name(version):
    return f"oppdatering-{version}.zip"


def ready(folder):
    """The update that is downloaded and can be installed, or None."""
    try:
        update = open_signed((folder / "ny.json").read_bytes())
        if not wanted(update):
            return None
        check_zip((folder / "ny.zip").read_bytes(), update)
        return update
    except FileNotFoundError:
        return None
    except Exception as e:
        log.warning("Updates: cannot use the download: %s", e)
        return None


def install(folder, versions=HERE.parent):
    """Unpack the downloaded version next to this one. It is used from the next start. True if it worked."""
    try:
        update = open_signed((folder / "ny.json").read_bytes())
        data = (folder / "ny.zip").read_bytes()
        check_zip(data, update)
        if not wanted(update, versions):
            return False
        target = versions / update["version"]
        if not (target / "app.py").exists():
            unpacked = versions / f"ny-{update['version']}-{time.time_ns()}"
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(unpacked)
            if not (unpacked / "app.py").is_file():
                raise ValueError("no app in the zip file")
            for left in range(10, -1, -1):      # an antivirus program may be reading the new files
                try:
                    os.rename(unpacked, target)
                    break
                except PermissionError:
                    if not left:
                        raise
                    time.sleep(0.5)
        log.info("Updates: %s is installed", update["version"])
        return True
    except Exception:
        log.exception("Updates: could not install")
        return False


# ---- going back ----
def others(versions=HERE.parent):
    """(the version to go back to, a newer one that was left), or None for each that does not exist."""
    older, newer = [], []
    if launcher() or versions != HERE.parent:
        for f in versions.iterdir():
            if (f / "app.py").is_file() and f.name.replace(".", "").isdigit() and f.name != VERSION:
                if number(f.name) > number(VERSION):
                    newer.append(f.name)
                elif not (f / "bad").exists():
                    older.append(f.name)
    return (max(older, key=number) if older else None), (max(newer, key=number) if newer else None)


def go_back(versions=HERE.parent):
    """Use the version before this one from the next start. True if it worked."""
    try:
        (versions / VERSION / "bad").write_text("went back", encoding="utf-8")
        return True
    except OSError:
        log.exception("Could not go back")
        return False


def use_again(version, versions=HERE.parent):
    """Use a newer version again after going back from it, or after it failed."""
    try:
        (versions / version / "tries").unlink(missing_ok=True)
        (versions / version / "bad").unlink(missing_ok=True)
        return True
    except OSError:
        log.exception("Could not use %s again", version)
        return False


def works():
    """Called when the app has been running for a little while. Checks the parts that are loaded late."""
    import cv2  # noqa: F401
    import numpy  # noqa: F401
    import pyopticfilm  # noqa: F401

    if launcher():
        try:
            (HERE / "ok").write_text("", encoding="utf-8")
        except OSError:
            log.exception("Could not write ok")


def restart():
    subprocess.Popen([sys.executable, "-s", "-E", str(launcher()), *sys.argv[1:]], cwd=launcher().parent)
