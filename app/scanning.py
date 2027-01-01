# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs the scanner on its own thread, so that the window never freezes."""
import logging
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal, Slot

import imaging

log = logging.getLogger("negativscanneren")
SUPPORTED = (0x130D, 0x1825)   # the two versions of the OpticFilm 8200i
RECALIBRATE_AFTER = 45 * 60    # seconds

NOT_FOUND = "Finner ikke skanneren.\nSjekk at den er slått på og at kabelen sitter i."
WRONG_DRIVER = ("Får ikke kontakt med skanneren.\nPå en ny PC må driveren byttes én gang, se «Les meg». "
                "Ellers kan et annet skanneprogram være åpent.")
FAILED = "Skanningen stoppet.\nSlå skanneren av og på, vent litt, og prøv igjen."


def keep_awake(on):
    """Stop Windows from going to sleep in the middle of a scan."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


class ScannerWorker(QObject):
    found = Signal(bool)
    progress = Signal(int)              # percent
    finished = Signal(object, int)      # imaging.Result, dpi
    failed = Signal(str)                # text for the user
    cancelled = Signal()

    def __init__(self, simulate=False, data=None):
        super().__init__()
        self._data = data       # folder for the log
        self.cancel = threading.Event()
        self._simulate = simulate
        self._scanner = None
        self._opened = 0.0

    def _device(self):
        from pyopticfilm.usb.device import find_devices

        return next((d for d in find_devices() if d.product_id in SUPPORTED), None)

    def _open(self):
        from pyopticfilm import Scanner
        from pyopticfilm.exceptions import DeviceNotFoundError

        if self._scanner and time.monotonic() - self._opened > RECALIBRATE_AFTER:
            self.close()
        if self._scanner is None:
            if self._simulate:
                from pyopticfilm.device.select import model_for_device

                self._scanner = Scanner.open_fake(model_for_device(0x130D, 0))
            else:
                device = self._device()
                if device is None:
                    raise DeviceNotFoundError("no 8200i")
                self._scanner = Scanner.open(device.device_id)
            self._opened = time.monotonic()
        return self._scanner

    @Slot()
    def check(self):
        try:
            self.found.emit(self._simulate or self._device() is not None)
        except Exception:
            log.exception("Could not look for the scanner")
            self.found.emit(False)

    @Slot(bool, bool, bool)
    def scan(self, negative, clean, large):
        from pyopticfilm.exceptions import DeviceNotFoundError, DriverBindingError, ScanCancelled

        dpi = 3600 if large else 1800
        start = time.monotonic()
        keep_awake(True)
        try:
            scanner = self._open()
            image = scanner.scan(
                resolution=dpi, mode="color", cancel=self.cancel,
                infrared=clean and scanner.model.supports_infrared,
                progress=lambda f: self.progress.emit(int(f * 100)))
            scanned = time.monotonic()
            result = imaging.develop_both(image, negative)
            # The library turns the picture the right way round for the newer scanner,
            # but leaves it mirrored for the older one (130D).
            if not getattr(scanner.model, "mirror_x", False):
                result = imaging.unmirror(result)
            log.info("Scan ok: %s dpi, clean=%s, %.0f s, picture %.1f s, size %s", dpi, clean,
                     scanned - start, time.monotonic() - scanned, result.picture.shape)
            self.finished.emit(result, dpi)
            if self._data and image.ir is not None:
                try:
                    imaging.keep_for_checking(image, self._data / "siste-skann.zip")
                except Exception:
                    log.exception("Could not keep the infrared data")
        except ScanCancelled:
            log.info("Cancelled")
            self.cancelled.emit()
        except DeviceNotFoundError:
            self._fail(NOT_FOUND)
        # On Windows, opening a device that has another driver gives NotImplementedError.
        except (DriverBindingError, NotImplementedError):
            self._fail(WRONG_DRIVER)
        except Exception:
            self._fail(FAILED)
        finally:
            keep_awake(False)

    def _fail(self, text):
        log.exception("Scan failed")
        self.close()
        self.failed.emit(text)

    @Slot()
    def close(self):
        if self._scanner:
            try:
                self._scanner.close()
            except Exception:
                log.exception("Close failed")
        self._scanner = None
