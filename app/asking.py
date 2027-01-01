# SPDX-License-Identifier: GPL-3.0-or-later
"""The questions about a picture that was kept. They are asked while the next one is scanned."""
from datetime import date

from PySide6.QtCore import QRectF, QStringListModel, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCompleter, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from steps import rounded
from tagpages import DECADES
from tags import KINDS, tidy, tidy_text
from widgets import GoButton, button

TRIPS = ("Jobbreise", "Privat reise")       # these can have a name
SHARED = {"place": "", "decade": 0, "year": 0, "kind": "", "trip": ""}     # the same for pictures that belong together


def short(text, most):
    return (text if len(text) <= most else text[:most - 1] + "…").replace("&", "&&")


def read_year(text):
    """A year such as 1987 or 87. None if it is not one."""
    text = text.strip()
    if not text.isdecimal() or len(text) not in (2, 4):
        return None
    now = date.today().year
    year = int(text)
    if len(text) == 2:
        year += 2000 if 2000 + year <= now else 1900
    return year if 1850 <= year <= now else None


class Photo(QWidget):
    """The picture that the questions are about."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(180, 200)
        self.pixmap = None

    def show_pixmap(self, pixmap):
        self.pixmap = pixmap
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillPath(rounded(QRectF(self.rect()), 10), QColor("#1f1f1f"))
        if self.pixmap:
            room = QRectF(self.rect()).adjusted(10, 10, -10, -10)
            size = self.pixmap.size().toSizeF().scaled(room.size(), Qt.KeepAspectRatio)
            place = QRectF(0, 0, size.width(), size.height())
            place.moveCenter(room.center())
            p.drawPixmap(place, self.pixmap, QRectF(self.pixmap.rect()))
        p.end()


class AskPage(QWidget):
    """One question at a time. Every question needs an answer, but «Vet ikke» is one too."""
    done = Signal()
    back_out = Signal()         # back from the first question
    changed = Signal()          # another question came up
    stop_scan = Signal()

    def __init__(self, act, library):
        super().__init__()
        self.act, self.library = act, library
        self.last = {}          # the answers about the picture before this one
        self.last_pixmap = None     # that picture, if it is in the same cassette
        self.together = None    # if they belong together. None when that is not answered
        self.answers = {}       # only what has been answered
        self.key = ""
        self.can_go_back = False

        self.photo, self.last_photo = Photo(), Photo()
        self.photo_name = QLabel("Dette bildet", alignment=Qt.AlignCenter)
        self.last_name = QLabel("Forrige bilde", alignment=Qt.AlignCenter)
        self.photos = photos = QGridLayout()
        photos.setSpacing(10)
        for i, widgets in enumerate(((self.last_name, self.last_photo), (self.photo_name, self.photo))):
            photos.addWidget(widgets[0], 0, i)
            photos.addWidget(widgets[1], 1, i)
        photos.setRowStretch(1, 1)
        left = QWidget()
        left.setMinimumWidth(380)
        left.setLayout(photos)
        photos.setContentsMargins(0, 0, 0, 0)
        # how the scan is going
        self.scan_text = QLabel(objectName="strip", wordWrap=True)
        self.scan_bar = QProgressBar(textVisible=False)
        self.scan_bar.setStyleSheet("min-height: 12px; max-height: 12px;")
        self.scan_stop = button("Avbryt", self.stop_scan.emit, None, "small", 40)
        self.strip = QWidget(objectName="strip")
        self.strip.setAttribute(Qt.WA_StyledBackground)
        box = QGridLayout(self.strip)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(6)
        box.addWidget(self.scan_text, 0, 0)
        box.addWidget(self.scan_bar, 1, 0)
        box.addWidget(self.scan_stop, 0, 1, 2, 1)
        box.setColumnStretch(0, 1)

        self.title = QLabel(objectName="ask", wordWrap=True)
        self.more = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        self.buttons = []
        self.edit = QLineEdit(maxLength=60)
        self.edit.setMinimumHeight(52)
        self.words = QStringListModel(self)
        completer = QCompleter(self.words, self, caseSensitivity=Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.edit.setCompleter(completer)
        self.add = button("", lambda: self.act(self.typed), style="wide", height=52)
        self.edit.textChanged.connect(lambda _: self.show_state())
        self.edit.returnPressed.connect(self.add.click)
        self.typing = QWidget()
        row = QHBoxLayout(self.typing)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.edit, 1)
        row.addWidget(self.add)
        self.text = QPlainTextEdit(tabChangesFocus=True)
        self.text.setFixedHeight(130)
        self.go = GoButton()
        self.go.setMinimumHeight(70)
        self.go.clicked.connect(lambda: self.act(self.press_go))
        self.error = QLabel(objectName="error", wordWrap=True)
        self.back = button("Tilbake", lambda: self.act(self.go_back), "back", "small")
        self.nobody = button("Ingen personer", lambda: self.act(lambda: self.answer(people=())), None, "small")
        self.unknown = button("Vet ikke", lambda: self.act(self.skip), None, "small")
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.back)
        foot.addStretch()
        foot.addWidget(self.nobody)
        foot.addWidget(self.unknown)

        side = QWidget()
        side.setFixedWidth(440)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.strip)
        layout.addWidget(self.title)
        layout.addWidget(self.more)
        layout.addLayout(self.grid)
        for w in (self.typing, self.text, self.go, self.error):
            layout.addWidget(w)
        layout.addStretch(1)
        layout.addLayout(foot)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)
        layout.addWidget(left, 1)
        layout.addWidget(side)

    # ---- the scan that is running ----
    def show_scan(self, text, percent=None, running=True):
        """text is empty when nothing is being scanned. percent is None when it is not known."""
        self.strip.setVisible(bool(text))
        self.scan_text.setText(text)
        self.scan_bar.setVisible(running)
        self.scan_stop.setVisible(running)
        self.scan_stop.setEnabled(True)
        self.scan_bar.setRange(0, 0 if percent is None else 100)
        self.scan_bar.setValue(percent or 0)

    # ---- from one question to the next ----
    def start(self, pixmap, can_go_back):
        self.photo.show_pixmap(pixmap)
        self.can_go_back = can_go_back
        self.ask("people")

    def forget(self):
        """The picture was not kept after all, or its answers are saved."""
        self.answers, self.together = {}, None

    def finished(self):
        """The answers are saved. The next picture may belong with this one."""
        self.last, self.last_pixmap = dict(self.answers), self.photo.pixmap
        self.forget()

    def new_cassette(self):
        """The first picture in the cassette gets all the questions."""
        self.last_pixmap = None

    def keys(self):
        """Who is in the picture is always asked. The rest can be the same as for the picture before."""
        together = ("together",) if self.last_pixmap else ()
        trip = ("trip",) if self.answers.get("kind") in TRIPS else ()
        rest = () if together and self.together else ("place", "when", "kind", *trip)
        return ("people", *together, *rest, "text")

    def ask(self, key):
        self.key = key
        self.error.hide()
        self.edit.clear()
        for w in (self.last_name, self.last_photo, self.photo_name):
            w.setVisible(key == "together")
        for i in (0, 1):
            self.photos.setColumnStretch(i, 1 if key == "together" or i else 0)
        self.photos.setHorizontalSpacing(10 if key == "together" else 0)
        {"people": self.ask_people, "together": self.ask_together, "place": self.ask_place, "when": self.ask_when,
         "kind": self.ask_kind, "trip": self.ask_trip, "text": self.ask_text}[key]()
        self.back.setVisible(key != "people" or self.can_go_back)
        self.changed.emit()
        if key == "text":
            self.text.setFocus()
        elif key == "people":
            self.edit.setFocus()

    def answer(self, **values):
        self.answers.update(values)
        if self.answers.get("kind") not in TRIPS and "kind" in values:
            self.answers["trip"] = ""
        keys = self.keys()
        at = keys.index(self.key) + 1
        if at < len(keys):
            self.ask(keys[at])
        else:
            self.done.emit()

    def go_back(self):
        keys = self.keys()
        at = keys.index(self.key)
        if at:
            self.ask(keys[at - 1])
        else:
            self.back_out.emit()

    def skip(self):
        self.answer(**{"people": {"people": ()}, "when": {"decade": 0, "year": 0}}.get(self.key, {self.key: ""}))

    def say(self, text):
        self.error.setText(text)
        self.error.show()

    # ---- the questions ----
    def lay_out(self, title, choices=(), more="", hint="", add="Neste", go="", unknown="Vet ikke", columns=2, height=50):
        """choices are (text, what it does, is it chosen). chosen is None for a button that answers at once."""
        self.title.setText(title)
        self.more.setVisible(bool(more))
        self.more.setText(more)
        for b in self.buttons:
            self.grid.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.buttons = []
        for i, (text, action, chosen) in enumerate(choices):
            b = button(short(text, 32 // columns), lambda a=action: self.act(a), style="choice", height=height)
            b.setToolTip(text)
            if chosen is not None:
                b.setCheckable(True)
                b.setChecked(chosen)
            self.grid.addWidget(b, i // columns, i % columns)
            self.buttons.append(b)
        self.typing.setVisible(bool(hint))
        self.edit.setPlaceholderText(hint)
        self.add.setText(add)
        self.go.setVisible(bool(go))
        self.go.setText(go)
        self.text.setVisible(self.key == "text")
        self.nobody.setVisible(self.key == "people")
        self.unknown.setVisible(bool(unknown))
        self.unknown.setText(unknown)
        self.show_state()

    def show_state(self):
        typed = bool(tidy(self.edit.text()))
        self.add.setEnabled(typed)
        if self.key == "people":
            self.go.setEnabled(typed or bool(self.answers.get("people")))
        else:
            self.go.setEnabled(True)

    def ask_people(self):
        chosen = self.answers.get("people", ())
        names = list(dict.fromkeys((*chosen, *self.library.used("people"))))
        self.words.setStringList(names)
        names = names[:max(6, len(chosen))]
        self.lay_out("Hvem er på bildet?", [(n, lambda n=n: self.toggle(n), n in chosen) for n in names],
                     "Trykk på alle du ser." if names else "", "Skriv et navn", "Legg til", "Neste", columns=3 if len(names) > 6 else 2)

    def toggle(self, name):
        chosen = self.answers.get("people", ())
        self.answers["people"] = tuple(n for n in chosen if n != name) if name in chosen else (*chosen, name)
        self.ask_people()

    def ask_together(self):
        """One look at both pictures, in place of four questions. Ja and Nei are equally large, and none is chosen."""
        self.last_photo.show_pixmap(self.last_pixmap)
        last = self.last
        year, decade = last.get("year", 0), last.get("decade", 0)
        known = [last.get("place", ""), str(year) if year else f"{decade}-årene" if decade else "",
                 last.get("trip", "") or last.get("kind", "")]
        known = ", ".join(filter(None, known))
        self.lay_out("Hører disse sammen?",
                     [(text, lambda yes=yes: self.belongs(yes), True if self.together is yes else None)
                      for text, yes in (("Ja", True), ("Nei", False))],
                     "Er de fra samme sted og samme tid?" + (f"\nForrige bilde: {known}" if known else ""),
                     unknown="", height=78)

    def belongs(self, yes):
        if self.together and not yes:       # he changed his mind
            for field in SHARED:
                self.answers.pop(field, None)
        self.together = yes
        self.answer(**({f: self.last.get(f, empty) for f, empty in SHARED.items()} if yes else {}))

    def one(self, field, title, hint, unknown="Vet ikke", first=()):
        """A question with one answer, where new answers can be typed."""
        used = list(dict.fromkeys((*first, *self.library.used(field))))
        self.words.setStringList(used)
        now = self.answers.get(field)       # answered before, and back again
        self.lay_out(title, [(w, lambda w=w: self.answer(**{field: w}), True if w == now else None)
                             for w in used][:6], hint=hint, unknown=unknown)

    def ask_place(self):
        self.one("place", "Hvor er det tatt?", "Skriv et sted")

    def ask_kind(self):
        self.one("kind", "Hva slags bilde er det?", "Finn på noe eget", first=KINDS)

    def ask_trip(self):
        self.one("trip", "Hvilken tur var det?", "For eksempel Portugal 1987", "Ingen bestemt tur")

    def ask_when(self):
        year = self.last.get("year", 0)
        self.words.setStringList([])
        self.lay_out("Omtrent når?",
                     [*([(str(year), lambda: self.answer(decade=year // 10 * 10, year=year), None)] if year else []),
                      *((f"{d}-årene", lambda d=d: self.answer(decade=d, year=0), None) for d in DECADES)],
                     hint="Eller skriv et årstall", columns=3)

    def ask_text(self):
        self.text.setPlainText(self.answers.get("text", ""))
        self.lay_out("Vil du skrive noe om bildet?", go="Lagre teksten", unknown="Hopp over")
        self.text.setPlaceholderText("For eksempel hva som skjedde rett før")

    # ---- answers ----
    def typed(self):
        text = tidy(self.edit.text())
        if not text:
            return
        if self.key == "people":
            self.add_name()
            self.ask_people()
            self.edit.setFocus()
        elif self.key == "when":
            year = read_year(text)
            if year:
                self.answer(decade=year // 10 * 10, year=year)
            else:
                self.say("Skriv årstallet med fire tall, for eksempel 1987.")
        else:
            self.answer(**{self.key: self.library.spelling(self.key, text)})

    def add_name(self):
        """Several names can be typed with commas between them."""
        for text in self.edit.text().split(","):
            name = self.library.spelling("people", text)
            chosen = self.answers.get("people", ())
            if name and name.casefold() not in (c.casefold() for c in chosen):
                self.answers["people"] = (*chosen, name)
        self.edit.clear()

    def press_go(self):
        if self.key == "people":
            self.add_name()
            if self.answers.get("people"):
                self.answer()
        else:
            self.answer(text=self.typed_text())

    def typed_text(self):
        return tidy_text(self.text.toPlainText())

    def so_far(self):
        """What has been answered, also what is being written now. For when the app is closed."""
        if self.key == "text" and self.typed_text():
            return {**self.answers, "text": self.typed_text()}
        return dict(self.answers)
