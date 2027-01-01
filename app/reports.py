# SPDX-License-Identifier: GPL-3.0-or-later
"""Reports about pictures that came out wrong.

A report is a zip file with the raw scan, the finished picture, the settings and the log. It is
made on this PC first, and then moved to a folder that somebody has chosen, such as one that is
shared through a cloud service. Nothing is sent anywhere by the app itself.
"""
import json
import logging
import os
import platform
import shutil
import threading
import zipfile
from datetime import datetime
from pathlib import Path

import cv2

import imaging

log = logging.getLogger("negativscanneren")
NAME = "Negativscanneren-rapporter"     # the folder that is looked for when choosing

MOVING = threading.Lock()


def waiting(data):
    """Where reports stay until they can be moved."""
    return data / "rapporter"


def chosen(data):
    """The folder for reports, or None if nobody has chosen one."""
    try:
        return Path(json.loads((data / "rapportmappe.json").read_text(encoding="utf-8"))["folder"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("Reports: cannot read which folder is chosen")
        return None


def choose(data, folder):
    """Use this folder from now on. OSError if nothing can be saved there."""
    test = Path(folder) / "test.tmp"
    test.write_bytes(b"test")
    test.unlink(missing_ok=True)
    part = data / "rapportmappe.part"
    part.write_text(json.dumps({"folder": str(folder)}), encoding="utf-8")
    os.replace(part, data / "rapportmappe.json")
    log.info("Reports: the folder is chosen")


def png(picture):
    """Lossless, 16 bits when the picture has that. Little compression, to be quick."""
    if picture.ndim == 3:
        picture = picture[..., ::-1]
    worked, data = cv2.imencode(".png", picture, (cv2.IMWRITE_PNG_COMPRESSION, 1))
    if not worked:
        raise ValueError("could not make a png")
    return data.tobytes()


def make(data, result, changes, info):
    """Pack a report on this PC. changes is (light, turns, mirror, original)."""
    light, turns, mirror, original = changes
    folder = waiting(data)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"Rapport {datetime.now():%Y-%m-%d %H.%M.%S}"
    part = folder / f"{name}.part"
    picture = result.original if original else result.picture
    info = {**info, "light": light, "turns": turns, "mirror": mirror, "original_kept": original,
            "picture_at": [int(n) for n in result.at], "picture_size": list(result.picture.shape[:2]),
            "made": datetime.now().isoformat(timespec="seconds"), "windows": platform.platform()}
    try:
        with zipfile.ZipFile(part, "w") as z:
            z.writestr("info.json", json.dumps(info, ensure_ascii=False, indent=1))
            z.writestr("ferdig.png", png(imaging.adjust(picture, light, turns, mirror)))
            if result.raw is not None:
                z.writestr("raa.png", png(result.raw.rgb))
                if result.raw.ir is not None:
                    z.writestr("infrarod.png", png(result.raw.ir))
            for file in sorted(data.glob("logg.txt*")):
                z.write(file, file.name, zipfile.ZIP_DEFLATED)
    except BaseException:
        part.unlink(missing_ok=True)        # half a report is of no use
        raise
    os.replace(part, folder / f"{name}.zip")
    log.info("Reports: %s is made, %.0f MB", name, (folder / f"{name}.zip").stat().st_size / 1e6)


def deliver(data):
    """Move what is waiting to the chosen folder. True if nothing is left on this PC.

    A missing folder is not made again: then it would not be the one that is shared.
    """
    with MOVING:
        reports = sorted(waiting(data).glob("*.zip"))
        if not reports:
            return True
        folder = chosen(data)
        if folder is None or not folder.is_dir():
            log.warning("Reports: %s waiting, %s", len(reports), "the folder is missing" if folder else "no folder is chosen")
            return False
        try:
            for report in reports:
                target = folder / report.name
                part = target.with_suffix(".part")
                shutil.copyfile(report, part)
                if part.stat().st_size != report.stat().st_size:
                    raise OSError("the copy is not complete")
                os.replace(part, target)
                report.unlink()         # the copy is in place
            log.info("Reports: %s moved to the folder", len(reports))
            return True
        except OSError:
            log.exception("Reports: could not move them")
            return False
