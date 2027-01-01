# SPDX-License-Identifier: GPL-3.0-or-later
"""Negativscanneren: simple scanning of negatives and slides."""
import errno
import logging
import logging.handlers
import platform
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QFile, QLockFile, QSize, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QProgressBar, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import imaging
import reports
import tags
import updates
from asking import AskPage
from books import Bin, Books
from finding import FindPage
from scanning import NOT_FOUND, ScannerWorker
from steps import Cassette, RowBar, ScanPicture, StepPage
from tagpages import TagPage
from tags import Library
from tour import SCREENS, Seen, Tour
from widgets import STYLE, GoButton, Preview, button

log = logging.getLogger("negativscanneren")
HERE = Path(__file__).resolve().parent


def recycle(path):
    """Move a file to the recycle bin. True if that worked."""
    file = QFile(str(path))
    if file.moveToTrash():
        return True
    log.warning("Recycle bin: %s", file.errorString())
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("window", wintypes.HWND), ("what", wintypes.UINT), ("source", wintypes.LPCWSTR),
                    ("target", wintypes.LPCWSTR), ("flags", wintypes.WORD), ("aborted", wintypes.BOOL),
                    ("names", wintypes.LPVOID), ("title", wintypes.LPCWSTR)]

    # Delete, with undo, without questions. Windows asks only if it cannot be undone.
    operation = Operation(None, 3, str(path) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    log.info("Recycle bin, second way: %s", result)
    return result == 0 and not operation.aborted


def why_not_saved(error):
    """Tell in plain words why a picture could not be saved."""
    if getattr(error, "errno", None) == errno.ENOSPC:
        return "Disken er full. Gjør plass, og prøv igjen."
    # Controlled folder access in Windows gives one of these two.
    if isinstance(error, (PermissionError, FileNotFoundError)):
        return ("Windows lar ikke programmet lagre i mappen Bilder.\n"
                "Åpne Windows Sikkerhet, og tillat pythonw.exe under «Styrt mappetilgang».")
    return "Noe gikk galt med lagringen."


class Window(QWidget):
    ask_check = Signal()
    ask_scan = Signal(bool, bool, bool)
    ask_close = Signal()
    reported = Signal(bool, bool)       # the report was made, and moved to the chosen folder

    def __init__(self, root, cache, simulate=False, update=None):
        super().__init__()
        self.setWindowTitle(f"Negativscanneren {updates.VERSION}")
        self.data = Path(cache).parent      # the log and the downloaded update are here too
        self.restart = False     # start again after closing, with another version
        self.root = Path(root)
        self.negative = True
        self.long_slides = False
        self.scanning = False
        self.saved = []          # pictures kept from this row
        self.row = {}            # number in the cassette -> small picture, or None if it was skipped
        self.slot, self.length = 1, 4
        self.looks = {}          # number -> tiny copy, to notice a picture that is scanned twice
        self.old_looks = []      # the same from the row before
        self.pending = None      # file and small picture that was kept, but has no answers yet
        self.asking = False      # the questions are showing
        self.waiting = None      # what to do about the scan after the questions
        self.step_name = ""      # which help belongs to the step that is showing
        self.changed_at = 0.0    # when the last step came up
        self.result = None       # last scan: finished picture and original, before any changes
        self.path = None
        self.dpi = 1800
        self.mirror = False      # kept for the rest of the row
        self.reset_changes()

        self.library = Library(self.root, cache)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._start_page())
        self.pages.addWidget(self._work_page())
        self.tag_page = TagPage(self.library)
        self.find_page = FindPage(self.library, Books(self.root, self.data),
                                  Bin(lambda path: recycle(path), self.data / "angre"))
        self.pages.addWidget(self.tag_page)
        self.pages.addWidget(self.find_page)
        self.tag_page.closed.connect(self.back_to_find)
        self.find_page.closed.connect(self.show_start)
        self.find_page.edit_tags.connect(self.change_tags)
        self.find_page.shown.connect(self.screen_changed)
        self.find_page.help.connect(self.show_help)
        self.tag_page.help.connect(self.show_help)
        # Those who have pictures already, are only told what is new.
        self.tour = Tour(self, Seen(self.data / "hjelp.json", any(self.root.glob("*/*.jpg"))))
        self.tour_timer = QTimer(self, interval=150, singleShot=True)    # when everything is in its place
        self.tour_timer.timeout.connect(lambda: self.tour.start(self.screen_name(), by_itself=True))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 14, 24, 14)
        layout.addWidget(self.pages)

        self.thread = QThread()
        self.worker = ScannerWorker(simulate, Path(cache).parent)
        self.worker.moveToThread(self.thread)
        self.ask_check.connect(self.worker.check)
        self.ask_scan.connect(self.worker.scan)
        self.ask_close.connect(self.worker.close, Qt.BlockingQueuedConnection)
        self.worker.found.connect(self.on_found)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.failed.connect(self.on_stopped)
        self.worker.cancelled.connect(self.on_cancelled)
        self.thread.start()

        self.reporting = None    # the thread that packs a report
        self.reported.connect(self.on_reported)
        self.search = QTimer(self, interval=3000)
        self.search.timeout.connect(self.ask_check)
        self.save_timer = QTimer(self, interval=500, singleShot=True)
        self.save_timer.timeout.connect(self.save)
        if update:
            self.show_update(update)
        else:
            self.show_start()

    # ---- pages ----
    def _start_page(self):
        page = QWidget()
        title = QLabel("Hva vil du skanne?", objectName="title", alignment=Qt.AlignCenter)
        self.kind_buttons = []
        row = QHBoxLayout()
        row.setSpacing(24)
        row.addStretch()
        for text, icon, negative in (("Negativer", "film", True), ("Lysbilder", "slide", False)):
            b = QToolButton(text=text, icon=QIcon(f"icons:{icon}.png"), iconSize=QSize(64, 64),
                            toolButtonStyle=Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(330, 180)
            b.clicked.connect(lambda _=False, n=negative: self.begin(n))
            self.kind_buttons.append(b)
            row.addWidget(b)
        row.addStretch()
        self.status = QLabel(objectName="message", alignment=Qt.AlignCenter, wordWrap=True)
        self.status.setMinimumHeight(64)
        self.clean = QCheckBox("Fjern støv og riper (tar omtrent dobbelt så lang tid)", checked=True)
        self.large = QCheckBox("Ekstra store bilder (tar lengre tid)")
        choices = QVBoxLayout()
        choices.setSpacing(4)
        choices.addWidget(self.clean)
        choices.addWidget(self.large)
        middle = QHBoxLayout()
        middle.addStretch()
        middle.addLayout(choices)
        middle.addStretch()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(self.status)
        layout.addLayout(row)
        layout.addSpacing(6)
        layout.addLayout(middle)
        layout.addStretch(2)
        foot = QGridLayout()
        self.find_button = button("Finn bilder", self.show_find, "search")
        self.version_button = button(f"Versjon {updates.VERSION}", self.show_version, style="version", height=36)
        self.start_help = button("Hjelp", self.show_help, "help")
        foot.addWidget(self.start_help, 0, 0, Qt.AlignLeft)
        foot.addWidget(self.find_button, 0, 1, Qt.AlignCenter)
        foot.addWidget(self.version_button, 0, 2, Qt.AlignRight | Qt.AlignBottom)
        foot.setColumnStretch(0, 1)
        foot.setColumnStretch(2, 1)
        layout.addLayout(foot)
        return page

    def _work_page(self):
        """The scanning. The boxes at the top stay, and the steps change below them."""
        page = QWidget()
        self.count = QLabel(objectName="small")
        self.row_bar = RowBar()
        self.top = QWidget()
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        self.work_help = button("Hjelp", self.show_help, "help", "small", 42)
        top.addWidget(self.work_help)
        top.addSpacing(10)
        top.addWidget(self.count)
        top.addStretch()
        top.addWidget(self.row_bar)
        self.cassette = Cassette()
        self.move_page = StepPage(self.act, self.cassette)
        self.talk_page = StepPage(self.act)
        self.steps = QStackedWidget()
        for step in (self.move_page, self._scanning_page(), self._picture_page(), self.talk_page,
                     self._ask_page(), self._report_page()):
            self.steps.addWidget(step)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.top)
        layout.addWidget(self.steps, 1)
        return page

    def _ask_page(self):
        self.ask_page = AskPage(self.act, self.library)
        self.ask_page.done.connect(self.answered)
        self.ask_page.back_out.connect(self.before_questions)
        self.ask_page.stop_scan.connect(self.stop_scan)
        self.ask_page.changed.connect(self.question_changed)
        return self.ask_page

    def _scanning_page(self):
        self.scanning_page = QWidget()
        self.scanning_title = QLabel(objectName="step", alignment=Qt.AlignCenter)
        self.message = QLabel(objectName="message", alignment=Qt.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setFixedWidth(600)
        self.cancel_button = button("Avbryt", self.stop_scan, "cancel")
        layout = QVBoxLayout(self.scanning_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(ScanPicture(), alignment=Qt.AlignHCenter)
        layout.addWidget(self.scanning_title)
        layout.addWidget(self.message)
        layout.addWidget(self.bar, alignment=Qt.AlignHCenter)
        layout.addStretch(1)
        layout.addWidget(self.cancel_button, alignment=Qt.AlignLeft)
        return self.scanning_page

    def _picture_page(self):
        """The picture, and beside it: keep or discard, or is it scanned twice."""
        self.picture_page = QWidget()
        self.preview = Preview()
        self.view_button = button("Vis originalen", self.switch_view, "eye", "small", 42)
        self.view_button.setCheckable(True)
        self.keep_button = button("Behold originalen", self.keep_version, None, "small", 42)
        self.fit_button = button("Hele bildet", self.preview.fit, "fit", "small", 42)
        self.hint = QLabel("Rull med musen for å zoome", objectName="small")
        self.preview.zoomed.connect(lambda _: self.show_tools())
        tools = QWidget()       # keeps its height when the buttons come and go
        tools.setMinimumHeight(42)
        under = QHBoxLayout(tools)
        under.setContentsMargins(0, 0, 0, 0)
        under.addWidget(self.view_button)
        under.addWidget(self.keep_button)
        under.addStretch()
        under.addWidget(self.hint)
        under.addWidget(self.fit_button)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self.preview, 1)
        left.addWidget(tools)

        def side(title, *widgets):
            box = QWidget()
            layout = QVBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            label = QLabel(title, objectName="ask", wordWrap=True)
            layout.addWidget(label)
            for w in widgets:
                layout.addStretch(1) if w is None else layout.addWidget(w)
            self.sides.addWidget(box)
            return box, label

        def go(text, action):
            b = GoButton(text)
            b.clicked.connect(lambda: self.act(action))
            return b

        def other(text, action, icon=None, style="wide", height=58):
            return button(text, lambda: self.act(action), icon, style, height)

        self.sides = QStackedWidget()
        self.sides.setFixedWidth(360)
        # keep or discard
        self.edit_buttons = [button("Lysere", lambda: self.edit(light=1), "lighter"),
                             button("Mørkere", lambda: self.edit(light=-1), "darker"),
                             button("Roter", lambda: self.edit(turn=1), "rotate"),
                             button("Speilvend", self.flip, "mirror")]
        self.undo_button = button("Angre", self.undo, "undo")
        edits = QWidget()
        grid = QGridLayout(edits)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        for i, b in enumerate((*self.edit_buttons, self.undo_button)):
            grid.addWidget(b, i // 2, i % 2)
        self.yes_button = go("Behold", self.keep)
        self.discard_button = other("Forkast", self.drop, "discard")
        self.note = QLabel(objectName="small", wordWrap=True)
        self.report_button = button("Meld fra om bildet", lambda: self.act(self.show_report), None, "small", 42)
        self.keep_side, _ = side("Vil du beholde bildet?", self.yes_button, self.discard_button, self.note, None,
                                 QLabel("Endre bildet først, hvis du vil", objectName="small"), edits,
                                 self.report_button)
        # scanned twice
        self.twice_text = QLabel(objectName="message", wordWrap=True)
        self.twice_go = go("Ja, prøv igjen", self.not_moved)
        self.twice_new = other("Nei, det er et nytt bilde", self.show_keep)
        self.twice_side, self.twice_title = side("", self.twice_text, self.twice_go, self.twice_new, None)

        layout = QHBoxLayout(self.picture_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)
        layout.addLayout(left, 1)
        layout.addWidget(self.sides)
        return self.picture_page

    def _question(self, title, *rows, foot):
        """A page with a question in the middle. rows are widgets, foot is (left, right)."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addStretch(1)
        layout.addWidget(QLabel(title, objectName="step", alignment=Qt.AlignCenter))
        for w in rows:
            w.setFixedWidth(880)
            layout.addWidget(w, alignment=Qt.AlignHCenter)
        layout.addStretch(1)
        below = QHBoxLayout()
        below.addWidget(foot[0])
        below.addStretch()
        below.addWidget(foot[1])
        layout.addLayout(below)
        return page

    @staticmethod
    def _grid(buttons, columns):
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(12)
        for i, b in enumerate(buttons):
            grid.addWidget(b, i // columns, i % columns)
        return box

    WRONG = ("Striper eller flekker", "Rare farger", "Uskarpt", "Noe annet")

    def _report_page(self):
        choices = [button(text, lambda t=text: self.act(lambda: self.report(t)), style="wide", height=90)
                   for text in self.WRONG]
        self.report_page = self._question(
            "Hva er galt med bildet?", self._grid(choices, 2),
            foot=(button("Tilbake", lambda: self.act(self.show_keep), "back"),
                  button("Hopp over", lambda: self.act(lambda: self.report("")))))
        return self.report_page

    # ---- help ----
    def screen_name(self):
        """The name that this screen has in tour.py. Empty if there is no help for it."""
        page = self.pages.currentWidget()
        return ("tags" if page is self.tag_page else self.find_page.screen_name() if page is self.find_page
                else self.step_name if self.pages.currentIndex() else "start")

    def show_help(self):
        self.tour_timer.stop()
        self.tour.start(self.screen_name())

    def screen_changed(self):
        """Point at what he has not seen on this screen."""
        self.tour.stop()
        self.tour_timer.start()

    # ---- start page ----
    def show_start(self):
        self.not_kept()
        self.pages.setCurrentIndex(0)
        self.result = self.path = None
        self.status.setText("Ser etter skanneren …")
        for b in self.kind_buttons:
            b.setEnabled(False)
        self.ask_check.emit()
        self.search.start()
        self.screen_changed()

    def on_found(self, found):
        if self.pages.currentIndex() == 0:
            self.status.setText("Skanneren er klar." if found else NOT_FOUND)
            for b in self.kind_buttons:
                b.setEnabled(found)

    # ---- versions ----
    def show_update(self, update):
        news = str(update.get("news", "")).strip()
        self.talk_page.fill("Det finnes en ny versjon", "\n".join(filter(None, (
            news, "Det tar noen sekunder. Bildene dine blir ikke endret."))),
            go=("Oppdater nå", self.update_now), scan=False, other=("Senere", self.show_start))
        self.show_step(self.talk_page, boxes=False)

    def update_now(self):
        self.change_version(updates.install(self.data / "oppdatering"), "Oppdateringen ble ikke installert",
                            "Du kan bruke programmet som før.")

    def show_version(self):
        """Go back to the version before this one, if this one does not work well."""
        self.search.stop()
        older, newer = updates.others()
        self.talk_page.fill(
            f"Du bruker versjon {updates.VERSION}",
            "Virker den dårlig, kan du gå tilbake til den forrige. Bildene dine blir ikke endret." if older else "",
            go=("Til forsiden", self.show_start), scan=False, left=("Mappe for rapporter", self.show_report_folder),
            icon="folder", other=(f"Gå tilbake til versjon {older}", lambda: self.change_version(updates.go_back())) if older else None,
            right=(f"Bruk versjon {newer} igjen", lambda: self.change_version(updates.use_again(newer))) if newer else None)
        self.show_step(self.talk_page, boxes=False)

    def change_version(self, worked, title="Versjonen ble ikke byttet", text="Prøv å starte PC-en på nytt."):
        if worked:
            self.restart = True
            self.close()
        else:
            self.talk_page.fill(title, text, go=("Gå videre", self.show_start), scan=False)
            self.show_step(self.talk_page, boxes=False)

    # ---- reports about pictures that came out wrong ----
    def show_report(self):
        self.save_pending()
        self.show_step(self.report_page)

    def report(self, wrong):
        """Pack the report on another thread, because a large scan takes a while."""
        if self.reporting and self.reporting.is_alive():
            return
        result, changes = self.result, (self.light, self.turns, self.mirror, self.original)
        info = {"version": updates.VERSION, "wrong": wrong, "file": self.path.name, "negative": self.negative,
                "dpi": self.dpi, "number_in_row": self.slot}

        def work():
            made = moved = False
            try:
                reports.make(self.data, result, changes, info)
                made = True
                moved = reports.deliver(self.data)
            except Exception:
                log.exception("Reports: failed")
            self.reported.emit(made, moved)

        self.talk_page.fill("Lager rapporten …", "Det tar noen sekunder.")
        self.show_step(self.talk_page)
        self.reporting = threading.Thread(target=work, name="report")
        self.reporting.start()

    def on_reported(self, made, moved):
        if moved:
            title, text = "Takk! Rapporten er lagret", "Den ligger i mappen for rapporter."
        elif made:
            title, text = "Rapporten er lagret på denne PC-en", (
                "Mappen for rapporter ble ikke funnet, så den er ikke delt ennå.\n"
                "Programmet prøver igjen neste gang det åpnes.")
        else:
            title, text = "Rapporten ble ikke laget", "Bildet er ikke endret. Du kan fortsette som før."
        self.talk_page.fill(title, text, go=("Tilbake til bildet", self.show_keep), scan=False)
        self.show_step(self.talk_page)

    def show_report_folder(self, problem=""):
        """Chosen once, by the one who gets the reports."""
        folder = reports.chosen(self.data)
        text = (f"{folder}" if folder.is_dir() else f"Finner ikke {folder}") if folder else "Ingen mappe er valgt ennå."
        self.talk_page.fill("Mappe for rapporter", "\n".join(filter(None, (problem, text))),
                            go=("Til forsiden", self.show_start), scan=False,
                            other=("Velg mappe", self.choose_report_folder), left=("Tilbake", self.show_version))
        self.show_step(self.talk_page, boxes=False)

    def choose_report_folder(self):
        # Windows may keep Documents inside OneDrive, and there can be an ordinary one as well.
        documents = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))
        places = [p / reports.NAME for p in (documents, Path.home() / "Documents", Path.home())]
        start = next((p for p in (reports.chosen(self.data), *places) if p and p.is_dir()), documents)
        folder = QFileDialog.getExistingDirectory(self, "Velg mappe for rapporter", str(start))
        if not folder:
            return
        try:
            reports.choose(self.data, Path(folder))
        except OSError:
            log.exception("Reports: cannot use the folder")
            self.show_report_folder("Programmet får ikke lagre i den mappen. Velg en annen.")
            return
        threading.Thread(target=reports.deliver, args=(self.data,), daemon=True).start()
        self.show_report_folder("Mappen er valgt:")

    # ---- from one step to the next ----
    PAUSE = 0.4         # seconds. A double-click must not answer the next question too.

    def act(self, action):
        if time.monotonic() - self.changed_at >= self.PAUSE:
            action()

    def step_changed(self):
        self.changed_at = time.monotonic()

    def question_changed(self):
        self.step_changed()
        if self.asking and self.steps.currentWidget() is self.ask_page:
            self.step_name = self.question_name()
            self.screen_changed()

    def question_name(self):
        """The question with two pictures has its own help."""
        return "together" if self.ask_page.key == "together" else "ask"

    def show_step(self, page, boxes=True, name=""):
        """name is for the help, and is not needed for the pages that always show the same."""
        self.step_changed()
        if page is self.picture_page:
            name = "keep" if self.sides.currentWidget() is self.keep_side else "twice"
        self.step_name = name or {self.scanning_page: "scanning", self.ask_page: self.question_name()}.get(page, "")
        self.pages.setCurrentIndex(1)
        self.steps.setCurrentWidget(page)
        self.top.setVisible(boxes or self.step_name in SCREENS)
        self.work_help.setVisible(self.step_name in SCREENS)
        self.count.setVisible(boxes)
        self.row_bar.setVisible(boxes)
        self.count.setText("Negativer" if self.negative else "Lysbilder")
        last = page is self.ask_page and not self.scanning      # no picture is next
        self.row_bar.show_row(self.row, 0 if last else self.slot, self.length)
        if page is not self.ask_page:
            self.setFocus()     # so that Enter and space do not press a button by accident
        self.screen_changed()

    def begin(self, negative, switched=False):
        self.search.stop()
        try:
            imaging.try_folder(self.root)       # before the time is spent on a scan
        except OSError as e:
            log.exception("Cannot save in the folder")
            self.talk_page.fill("Bildene kan ikke lagres", why_not_saved(e), scan=False,
                                go=("Prøv igjen", lambda: self.begin(negative, switched)), left=("Tilbake", self.show_start))
            self.show_step(self.talk_page, boxes=False)
            return
        self.negative = negative
        self.long_slides = False     # slides in the cassette with six places
        self.library.refresh()      # the names and places for the questions
        self.looks = {}
        self.new_row()
        self.show_move(switched)

    def new_row(self):
        self.old_looks = list(self.looks.values())
        self.saved, self.row, self.looks = [], {}, {}
        self.slot, self.length = 1, 4
        self.not_kept()
        self.ask_page.new_cassette()
        self.mirror = False
        self.result = self.path = None
        self.reset_changes()

    def show_move(self, switched=False):
        """Ask for the cassette to be moved to the next picture, or put in."""
        n = self.slot
        first = n == 1
        self.cassette.show_move("insert" if first else "move", self.row, n, self.length, self.negative, self.long_slides)
        what = "filmen" if self.negative else "lysbildene"
        change = "" if not switched else "Bytt til kassetten for negativer. " if self.negative else "Sett lysbildene i kassetten. "
        can_go_back = self.result is not None and self.result_slot == n - 1 and (self.pending or self.discarded)
        self.move_page.fill(
            "Skyv kassetten inn til bilde 1" if first else f"Flytt kassetten til bilde {n}",
            f"{change}Den blanke siden av {what} skal ligge opp." if first else "",
            go=(f"Kassetten er {'inne' if first else 'flyttet'}. Skann bilde {n}", self.scan),
            left=("Tilbake", self.show_start) if first
            else (f"Tilbake til bilde {n - 1}", self.back_to_picture) if can_go_back else None,
            right=None if first else ("Det er ikke flere bilder på raden" if self.negative
                                      else "Det er ikke flere lysbilder", self.finish_row))
        self.show_step(self.move_page, name="insert" if first else "move")

    def back_to_picture(self):
        """Look at the last picture again, after it was kept or skipped."""
        self.not_kept()
        if self.slot not in self.row:
            self.slot -= 1
        self.row.pop(self.slot, None)
        self.looks.pop(self.slot, None)
        if self.path in self.saved:
            self.saved.remove(self.path)
        if self.discarded:
            self.show_discarded()
        else:
            self.show_keep()

    # ---- scanning ----
    def scan(self):
        self.save_pending()
        self.scanning = True
        self.worker.cancel.clear()
        self.scanning_title.setText(f"Skanner bilde {self.slot}")
        self.message.setText("Gjør klar skanneren. La kassetten stå i ro.")
        self.cancel_button.setEnabled(True)
        self.bar.setRange(0, 0)
        if self.pending:
            self.ask_page.show_scan(f"Skanner bilde {self.slot}. La kassetten stå i ro.")
            self.show_questions()
        else:
            self.show_step(self.scanning_page)
        self.ask_scan.emit(self.negative, self.clean.isChecked(), self.large.isChecked())

    def stop_scan(self):
        self.cancel_button.setEnabled(False)
        self.ask_page.scan_text.setText("Avbryter …")
        self.ask_page.scan_stop.setEnabled(False)
        self.message.setText("Avbryter …")
        self.worker.cancel.set()

    def on_progress(self, percent):
        if self.worker.cancel.is_set():
            return
        self.bar.setRange(0, 100)
        self.bar.setValue(percent)
        self.message.setText("La kassetten stå i ro." if percent < 100 else "Lager bildet …")
        if self.asking:
            self.ask_page.show_scan(f"Skanner bilde {self.slot}. La kassetten stå i ro.", percent)

    def on_finished(self, result, dpi):
        self.scanning = False
        self.result, self.result_slot, self.dpi = result, self.slot, dpi
        self.reset_changes()
        self.look = imaging.small_grey(result.picture)
        self.save_first()       # at once, also when the questions are not finished
        self.when_answered(f"Bilde {self.slot} er ferdig skannet og venter på deg. Ta den tiden du trenger.",
                           self.show_new_scan)

    def save_first(self):
        try:
            self.path = imaging.new_file(self.root, self.negative)
        except OSError as e:
            log.exception("No folder")
            self.path, self.save_error = None, e
        if not (self.path and self.save()):
            self.path = None

    def save_new(self):
        self.save_first()
        self.show_new_scan()

    def show_new_scan(self):
        """Show a new scan. If it could not be saved, it is kept here, so that it can be tried again."""
        if self.path is None:
            self.talk_page.fill(f"Bilde {self.slot} er ikke lagret ennå", why_not_saved(self.save_error), scan=False,
                                go=("Prøv å lagre igjen", self.save_new),
                                left=("Avslutt uten å lagre", self.leave_unsaved))
            self.show_step(self.talk_page)
            return
        twice = next((n for n, look in self.looks.items() if imaging.same_picture(look, self.look)), 0)
        if twice or any(imaging.same_picture(look, self.look) for look in self.old_looks):
            self.show_twice(twice)
        else:
            self.show_keep()

    def leave_unsaved(self):
        self.result = None
        self.finish_row() if self.saved else self.show_start()

    def on_cancelled(self):        # not a lambda: that would run on the thread of the scanner
        self.on_stopped("Skanningen er avbrutt")

    def on_stopped(self, text):
        """The scan did not give a picture."""
        self.scanning = False
        self.when_answered(f"Bilde {self.slot} ble ikke skannet. Det tar vi etter spørsmålene.",
                           lambda: self.show_stopped(text))

    def show_stopped(self, text):
        title, _, more = text.partition("\n")
        self.talk_page.fill(title.rstrip("."), more, go=(f"Skann bilde {self.slot} på nytt", self.scan),
                            left=("Avslutt", self.finish_row if self.saved else self.show_start))
        self.show_step(self.talk_page)

    # ---- the picture ----
    def show_side(self, side):
        self.sides.setCurrentWidget(side)
        self.view = self.original
        self.show_picture()
        self.show_step(self.picture_page)

    def show_keep(self):
        self.say("")
        self.show_side(self.keep_side)

    def show_twice(self, n):
        self.twice_title.setText(f"Dette ligner på bilde {n}" if n else "Dette bildet ligner på et fra forrige rad")
        self.twice_text.setText("Har du glemt å flytte kassetten?" if n else "Har du glemt å bytte rad?" if self.negative
                                else "Har du glemt å bytte lysbilder?")
        self.show_side(self.twice_side)

    def not_moved(self):
        """The same picture was scanned twice. Remove this one, and ask for the cassette to be moved."""
        if self.discard():
            self.result = self.path = None
            self.show_move()
        else:
            self.show_keep()
            self.say("Bildet ble ikke forkastet. Er det åpent i et annet program?")

    def show_tools(self):
        """Show the buttons that can be used just now."""
        if self.result is None:
            return
        self.undo_button.setEnabled(bool(self.history))
        editing = self.sides.currentWidget() is self.keep_side
        zoomed = self.preview.zoom > 1
        self.view_button.setVisible(editing)
        self.view_button.setChecked(self.view)
        self.view_button.setText("  Vis ferdig bilde" if self.view else "  Vis originalen")
        self.keep_button.setVisible(editing and self.view != self.original)
        self.keep_button.setText("Behold originalen" if self.view else "Behold ferdig bilde")
        self.hint.setVisible(not zoomed and self.keep_button.isHidden())
        # On a narrow screen there is no room for all three. A double-click does the same.
        self.fit_button.setVisible(zoomed and (self.keep_button.isHidden() or self.width() >= 1060))

    def keep(self):
        """Keep the picture. The questions about it come while the next one is scanned."""
        self.save_pending()
        if self.unsaved or not self.path.exists():      # the last change is not in the file
            if not self.save():
                return
        self.saved.append(self.path)
        picture = self.result.original if self.original else self.result.picture
        self.pending = self.path, self.small_picture(picture, 1000)
        self.row[self.slot] = self.small_picture(picture, 400)
        self.next_picture()

    def small_picture(self, picture, side):
        step = max(1, max(picture.shape[:2]) // side)
        small = imaging.adjust(picture[::step, ::step], self.light, self.turns, self.mirror)
        h, w, _ = small.shape
        return QPixmap.fromImage(QImage(small.data, w, h, 3 * w, QImage.Format_RGB888))

    # ---- the questions about the picture that was kept last ----
    def show_questions(self):
        self.asking = True
        self.ask_page.start(self.pending[1], can_go_back=not self.scanning)
        self.show_step(self.ask_page)

    def before_questions(self):
        """Back from the first question, when nothing is being scanned."""
        self.asking = False
        if self.slot not in self.row:
            self.show_move()
        elif self.negative:
            self.show_full()
        else:
            self.back_to_picture()

    def save_answers(self, answers):
        """True if they are in the file now."""
        return not (answers and self.library.update([self.pending[0]], **answers))

    def answered(self):
        """Save the answers, and go on to what has been waiting."""
        answers = self.ask_page.answers
        saved = self.save_answers(answers)
        if not saved and self.ask_page.error.isHidden():
            self.ask_page.say("Svarene ble ikke lagret. Er bildet åpent i et annet program? Prøv igjen.")
            return          # the second time, go on without them
        self.ask_page.finished()
        self.pending, self.asking = None, False
        then, self.waiting = self.waiting, None
        if then:
            then()
        elif self.scanning:
            self.show_step(self.scanning_page)
        else:
            self.show_new(not saved)

    def when_answered(self, text, action):
        """Do something about the scan now, or after the questions, so that they are not interrupted."""
        if self.asking:
            self.waiting = action
            self.ask_page.show_scan(text, running=False)
        else:
            action()

    def not_kept(self):
        """Nothing to ask about after all."""
        self.pending = self.waiting = None
        self.asking = False
        self.ask_page.forget()

    def drop(self):
        if self.discard():
            self.show_discarded()

    def show_discarded(self):
        n = self.slot
        more = f"Gå videre til bilde {n + 1}" if n < self.length else "Gå videre"
        self.talk_page.fill(f"Bilde {n} er forkastet", "Hva vil du gjøre nå?",
                            go=(f"Skann bilde {n} på nytt", self.scan), other=(more, self.skip),
                            left=("Angre, hent bildet tilbake", self.take_back), icon="undo")
        self.show_step(self.talk_page, name="discarded")

    def take_back(self):
        self.undo()
        if not self.discarded:
            note = self.note.text()
            self.show_keep()
            self.say(note)

    def skip(self):
        self.row[self.slot] = None
        self.next_picture()

    def next_picture(self):
        self.looks[self.slot] = self.look
        if self.slot < self.length:
            self.slot += 1
            self.show_move()
        elif self.negative:
            self.show_full()
        else:
            self.finish_row()

    # ---- changing the picture ----
    def reset_changes(self):
        """Begin with a new picture. Speilvend is kept for the whole row."""
        self.light = self.turns = 0
        self.original = False    # the original is saved, not the finished picture
        self.discarded = False
        self.unsaved = False     # the last try to save did not work
        self.view = False        # the original is showing
        self.history = []        # earlier states, for Angre
        self.tags = None         # tags of this picture, while it is discarded

    def state(self):
        return self.light, self.turns, self.mirror, self.original, self.discarded

    def edit(self, light=0, turn=0):
        if self.result is None or self.discarded:
            return
        before = self.state()
        self.light = max(-5, min(5, self.light + light))
        self.turns = (self.turns + turn) % 4
        self.changed(before)

    def flip(self):
        """Mirror this picture, and the rest of the row: they are usually from the same strip."""
        if self.result is None or self.discarded:
            return
        before = self.state()
        self.mirror = not self.mirror
        self.turns = -self.turns % 4    # so that a turned picture is flipped sideways too
        self.changed(before)
        self.say("Bildet er speilvendt. Det gjelder også resten av raden."
                 if self.mirror else "Bildet er ikke speilvendt lenger.")

    def changed(self, before):
        if self.state() != before:
            self.history.append(before)
            self.show_picture(keep=self.turns == before[1] and self.mirror == before[2])
            self.save_timer.start()

    def switch_view(self):
        """Switch between the finished picture and the original, without changing what is saved."""
        self.view = not self.view
        self.show_picture(keep=True)
        self.say("Dette er skanningen uten rens og beskjæring." if self.view else "Dette er det ferdige bildet.")

    def keep_version(self):
        """Save the version that is showing."""
        self.history.append(self.state())
        self.original = self.view
        self.save_timer.stop()
        if self.save():
            self.say("Originalen er lagret i stedet for det ferdige bildet."
                     if self.original else "Det ferdige bildet er lagret igjen.")
        self.show_tools()

    def discard(self):
        """Move the picture to the recycle bin. Angre brings it back until the next scan. True if it worked."""
        if self.result is None or self.discarded or self.path is None:
            return False
        self.save_pending()
        try:
            self.tags = tags.read(self.path)
            moved = recycle(self.path)
        except OSError:     # the file is gone already
            moved = False
        if not moved and self.path.exists():
            log.error("Could not discard %s", self.path.name)
            self.say("Bildet ble ikke forkastet. Er det åpent i et annet program?")
            return False
        self.history.append(self.state())
        self.discarded = True
        return True

    def undo(self):
        if not self.history:
            return
        was = self.state()
        self.light, self.turns, self.mirror, self.original, self.discarded = self.history.pop()
        self.view = self.original
        self.show_picture(keep=(self.turns, self.mirror, self.discarded) == (was[1], was[2], was[4]))
        if was[4]:      # it was discarded
            if self.save():
                self.say("Bildet er tilbake.")
        else:
            self.save_timer.start()
            self.say("Endringen er angret.")
        self.show_tools()

    def say(self, text):
        self.note.setText(text)

    def show_picture(self, keep=False):
        if self.result is None:
            return
        picture = self.result.original if self.view else self.result.picture
        self.preview.show_picture(picture, self.light, self.turns, self.mirror, self.place_in_original(), keep)
        self.show_tools()

    def place_in_original(self):
        """(y, x) of the picture that is showing, inside the original as it is turned now."""
        if self.view:
            return 0, 0
        (top, left), (h, w), (oh, ow) = self.result.at, self.result.picture.shape[:2], self.result.original.shape[:2]
        right, bottom = ow - left - w, oh - top - h
        if self.mirror:
            left, right = right, left
        for _ in range(self.turns):
            top, right, bottom, left = left, top, right, bottom
        return top, left

    def save(self):
        if self.result is None or self.path is None or self.discarded:
            return False
        picture = self.result.original if self.original else self.result.picture
        try:
            # It may have been tagged already, before going back to it.
            words = tags.read(self.path) if self.path.exists() else self.tags
            imaging.save(imaging.adjust(picture, self.light, self.turns, self.mirror), self.path, self.dpi)
            if words and words != tags.Tags():
                tags.write(self.path, words)
            self.unsaved = False
            return True
        except (OSError, ValueError) as e:
            log.exception("Could not save")
            self.unsaved, self.save_error = True, e
            self.say(f"Endringen er ikke lagret. {why_not_saved(e)}")
            return False

    def save_pending(self):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save()

    # ---- the end of a row ----
    def show_full(self):
        self.talk_page.fill(
            "Alle bildene på raden er skannet", "Er det flere bilder på denne raden?",
            go=("Nei, raden er ferdig", self.finish_row), scan=False,
            other=("Ja, skann ett bilde til", self.longer) if self.length < 6 else None,
            left=(f"Tilbake til bilde {self.slot}", self.back_to_picture))
        self.show_step(self.talk_page, name="full")

    def longer(self):
        self.length += 1
        self.slot = self.length
        self.long_slides = not self.negative
        self.show_move()

    def finish_row(self):
        """The questions about the last picture come at once, because nothing is scanned after it."""
        self.save_pending()
        if self.pending:
            self.ask_page.show_scan("")
            self.show_questions()
        else:
            self.show_new()

    def show_new(self, failed=False):
        n = self.slot if self.slot in self.row else max(1, self.slot - 1)     # where the cassette is now
        self.cassette.show_move("new", self.row, n, self.length, self.negative, self.long_slides)
        # Negatives were asked about this before the row was finished. Slides are mostly four at a time,
        # so there it is only a button, and not one more question.
        more = not self.negative and self.slot == self.length < 6 and self.slot in self.looks
        what = ("Raden er lagret. Sett inn neste rad" if self.negative else "Bildene er lagret. Sett inn nye lysbilder"
                ) if self.saved else "Sett inn neste rad" if self.negative else "Sett inn nye lysbilder"
        self.move_page.fill(
            what, "Noen bilder ble ikke merket. Du kan merke dem senere under «Finn bilder»." if failed else "",
            other=(f"Gå videre til bilde {n + 1} i samme kassett", self.longer) if more else None,
            go=(f"{'Ny rad er' if self.negative else 'Nye bilder er'} satt inn. Skann bilde 1", self.scan_new),
            left=(f"Bytt til {'lysbilder' if self.negative else 'negativer'}",
                  lambda: self.begin(not self.negative, switched=True)),
            right=("Avslutt for i dag", self.show_end), icon="slide" if self.negative else "film")
        self.show_step(self.move_page, boxes=False, name="new")

    def scan_new(self):
        self.new_row()
        self.scan()

    def show_end(self):
        self.talk_page.fill("Ferdig for i dag", "Bildene er lagret på PC-en. Ta kassetten ut av skanneren.",
                            go=("Til forsiden", self.show_start), scan=False)
        self.show_step(self.talk_page, boxes=False)

    # ---- finding pictures ----
    def show_find(self):
        self.search.stop()
        self.find_page.start()
        self.pages.setCurrentWidget(self.find_page)

    def change_tags(self, paths):
        self.tag_page.start(paths)
        self.pages.setCurrentWidget(self.tag_page)
        self.screen_changed()

    def back_to_find(self):
        self.find_page.resume()
        self.pages.setCurrentWidget(self.find_page)
        self.screen_changed()

    def closeEvent(self, event):
        self.save_pending()
        if self.asking and self.pending:
            self.save_answers(self.ask_page.so_far())
        if self.pages.currentWidget() is self.tag_page:
            self.tag_page.save()
        self.find_page.leave()
        if self.reporting:
            self.reporting.join(60)      # finish the report first
        self.search.stop()
        self.worker.cancel.set()     # stops a scan that is running, and parks the scanner
        self.ask_close.emit()
        self.thread.quit()
        self.thread.wait(20000)
        event.accept()


def works(app):
    """Tell start.py that this version works, or stop, so that it goes back to the one before."""
    try:
        updates.works()
    except Exception:
        log.exception("This version does not work")
        if updates.others()[0]:
            app.exit(3)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Negativscanneren")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    data.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(data / "logg.txt", maxBytes=1_000_000,
                                                   backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.excepthook = lambda *e: log.critical("Unexpected error", exc_info=e)
    log.info("Start: version %s, %s, Python %s", updates.VERSION, platform.platform(), platform.python_version())

    lock = QLockFile(str(data / "running.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, "Negativscanneren", "Negativscanneren er allerede åpen.")
        return 0
    pictures = Path(QStandardPaths.writableLocation(QStandardPaths.PicturesLocation))
    downloads = data / "oppdatering"
    window = Window(pictures / "Negativscanneren", data / "bilder.json", simulate="--simulate" in sys.argv,
                    update=updates.ready(downloads) if updates.launcher() else None)
    window.resize(1100, 700)
    window.showMaximized()
    QTimer.singleShot(4000, lambda: works(app))
    threading.Thread(target=reports.deliver, args=(data,), daemon=True).start()     # any that are waiting
    if updates.launcher():
        updates.look_later(downloads)
    result = app.exec()
    if window.restart:
        lock.unlock()
        updates.restart()
    return result


if __name__ == "__main__":
    sys.exit(main())
