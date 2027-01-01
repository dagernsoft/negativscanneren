# SPDX-License-Identifier: GPL-3.0-or-later
"""The screens for tagging pictures and for finding them again."""
from pathlib import Path

from PySide6.QtCore import QSize, QStringListModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

import logging

import tags
from tags import KINDS, tidy, tidy_text
from widgets import button

log = logging.getLogger("negativscanneren")

DECADES = (1940, 1950, 1960, 1970, 1980, 1990, 2000)
MOST = 200      # pictures shown at once


class Choice(QWidget):
    """A few buttons where at most one is chosen. Pressing it again clears it."""
    changed = Signal()

    def __init__(self, options, columns):
        super().__init__()
        self.value = None
        self.buttons = {}
        self.columns = columns
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.show_options(options)

    def show_options(self, options):
        for b in self.buttons.values():
            self.grid.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.buttons = {}
        for i, (value, text) in enumerate(options):
            b = QPushButton(text, checkable=True, objectName="choice")
            b.setMinimumHeight(50)
            b.clicked.connect(lambda _, v=value: self.press(v))
            b.setToolTip(text)
            b.setChecked(value == self.value)
            self.grid.addWidget(b, i // self.columns, i % self.columns)
            self.buttons[value] = b

    def press(self, value):
        self.set(None if value == self.value else value)
        self.changed.emit()

    def set(self, value):
        self.value = value
        for v, b in self.buttons.items():
            b.setChecked(v == value)


def kind_options(library, also=""):
    """The usual categories, and the latest ones he has made up."""
    own = [k for k in library.used("kind") if k not in KINDS and k != also]
    kinds = [*KINDS, *([also] if also and also not in KINDS else []), *own][:6]
    return [(k, (k if len(k) <= 14 else k[:13] + "…").replace("&", "&&")) for k in kinds]


class LastWordCompleter(QCompleter):
    """Suggests a tag for the last word in a list with commas."""

    def splitPath(self, path):
        return [path.split(",")[-1].strip()]

    def pathFromIndex(self, index):
        before = [w.strip() for w in self.widget().text().split(",")[:-1]]
        return ", ".join([*before, super().pathFromIndex(index)])


class TagField(QWidget):
    """A text field that suggests tags used before, with the latest as buttons."""

    def __init__(self, library, field, title, hint, many=False):
        super().__init__()
        self.library, self.field, self.many = library, field, many
        self.edit = QLineEdit(placeholderText=hint, maxLength=300 if many else 60)
        self.edit.setMinimumHeight(44)
        self.words = QStringListModel(self)
        completer = (LastWordCompleter if many else QCompleter)(self)
        completer.setModel(self.words)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.edit.setCompleter(completer)
        self.recent = [QPushButton(objectName="recent") for _ in range(3)]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        layout.addWidget(QLabel(title))
        layout.addWidget(self.edit)
        row = QHBoxLayout()
        row.setSpacing(8)
        for b in self.recent:
            b.setMinimumHeight(40)
            b.clicked.connect(lambda _, b=b: self.use(b.property("word")))
            row.addWidget(b, 1)
        layout.addLayout(row)

    def refresh(self):
        used = self.library.used(self.field)
        self.words.setStringList(used)
        for i, b in enumerate(self.recent):
            word = used[i] if i < len(used) else ""
            b.setProperty("word", word)
            b.setText((word if len(word) <= 13 else word[:12] + "…").replace("&", "&&"))
            b.setToolTip(word)
            b.setVisible(bool(word))

    def use(self, word):
        if not self.many:
            self.edit.setText(word)
        elif word not in self.value():
            self.edit.setText(", ".join([*self.value(), word]))

    def value(self):
        if not self.many:
            return self.library.spelling(self.field, self.edit.text())
        words = [self.library.spelling(self.field, w) for w in self.edit.text().split(",")]
        return tuple(dict.fromkeys(w for w in words if w))

    def set(self, value):
        self.edit.setText(", ".join(value) if self.many else value)


class Pictures(QListWidget):
    """Small pictures, loaded a few at a time so that the window stays quick."""

    def __init__(self, size):
        super().__init__(viewMode=QListView.IconMode, resizeMode=QListView.Adjust,
                         movement=QListView.Static, uniformItemSizes=True, spacing=6)
        self.setIconSize(QSize(size, size))
        self.setGridSize(QSize(size + 18, size + 40))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        blank = QPixmap(size, size)
        blank.fill(Qt.lightGray)
        self.blank = QIcon(blank)
        self.waiting = []
        self.timer = QTimer(self, interval=0)
        self.timer.timeout.connect(self._load_one)

    def show_files(self, paths):
        self.clear()
        self.waiting = []
        for path in paths:
            item = QListWidgetItem(self.blank, path.stem)
            item.setData(Qt.UserRole, str(path))
            self.addItem(item)
            self.waiting.append(item)
        self.waiting.reverse()
        self.timer.start()

    def _load_one(self):
        if not self.waiting:
            self.timer.stop()
            return
        item = self.waiting.pop()
        reader = QImageReader(item.data(Qt.UserRole))
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(self.iconSize(), Qt.KeepAspectRatio))
            image = reader.read()
            if not image.isNull():
                item.setIcon(QIcon(QPixmap.fromImage(image)))

    def chosen(self):
        return [Path(i.data(Qt.UserRole)) for i in self.selectedItems()]


class TagPage(QWidget):
    """All the tags of pictures chosen in the search."""
    closed = Signal()

    def __init__(self, library):
        super().__init__()
        self.library = library
        self.current = []       # the pictures the fields are showing
        self.loaded = {}        # field values when they were shown

        self.info = QLabel(wordWrap=True)
        self.pictures = Pictures(120)
        self.pictures.itemSelectionChanged.connect(self.selection_changed)
        self.all_button = button("Velg alle", self.pictures.selectAll, "all")
        left = QVBoxLayout()
        left.addWidget(self.info)
        left.addWidget(self.pictures, 1)
        left.addWidget(self.all_button)

        self.kind = Choice([(k, k) for k in KINDS], 3)
        self.fields = {
            "people": TagField(library, "people", "Hvem", "Navn, med komma mellom", many=True),
            "trip": TagField(library, "trip", "Tur", "For eksempel Portugal 1987"),
            "place": TagField(library, "place", "Sted", "For eksempel Bergen"),
            "company": TagField(library, "company", "Firma", "Hvem jobbet du for?"),
            "keywords": TagField(library, "keywords", "Stikkord", "For eksempel båt, møte", many=True)}
        self.text = QPlainTextEdit(placeholderText="Noen ord om bildet", tabChangesFocus=True)
        self.text.setFixedHeight(110)

        def page(*widgets):
            box = QWidget()
            layout = QVBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(10)
            for w in widgets:
                layout.addWidget(w)
            layout.addStretch(1)
            return box

        what = page(self.kind, *(self.fields[f] for f in ("people", "place", "trip")))
        more = page(QLabel("Tekst"), self.text, *(self.fields[f] for f in ("company", "keywords")))

        self.decade = Choice([*((d, f"{d}-årene") for d in DECADES), (0, "Vet ikke")], 2)
        self.part = Choice([("Tidlig", "Tidlig"), ("Midt i", "Midt i"), ("Sent", "Sent")], 3)
        self.part_label = QLabel("Vet du om det var tidlig eller sent?")
        self.decade.changed.connect(self.decade_changed)
        when = QWidget()
        layout = QVBoxLayout(when)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Omtrent når ble bildene tatt?"))
        layout.addWidget(self.decade)
        layout.addSpacing(8)
        layout.addWidget(self.part_label)
        layout.addWidget(self.part)
        layout.addStretch(1)

        self.steps = QStackedWidget()
        self.steps.addWidget(what)
        self.steps.addWidget(more)
        self.steps.addWidget(when)
        self.error = QLabel(wordWrap=True, objectName="error")
        self.back = button("Hopp over", self.go_back, height=60)
        self.next = button("Neste", self.go_next, style="next", height=60)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.back, 1)
        row.addWidget(self.next, 2)
        right = QVBoxLayout()
        right.addWidget(self.steps, 1)
        right.addWidget(self.error)
        right.addLayout(row)
        panel = QWidget()
        panel.setFixedWidth(500)
        right.setContentsMargins(0, 0, 0, 0)
        panel.setLayout(right)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        layout.addLayout(left, 1)
        layout.addWidget(panel)

    def start(self, paths):
        self.library.refresh()
        self.current = []
        self.error.hide()
        self.pictures.blockSignals(True)
        self.pictures.show_files(paths)
        self.pictures.selectAll()
        self.pictures.blockSignals(False)
        self.all_button.setVisible(len(paths) > 1)
        self.show_step(0)
        self.load()

    # ---- showing and saving ----
    def load(self):
        """Show the tags that all the chosen pictures have in common."""
        self.current = self.pictures.chosen()
        found = [self.library.tags(p) for p in self.current]

        def common(name, empty):
            values = {getattr(t, name) for t in found}
            return values.pop() if len(values) == 1 else empty

        for name, field in self.fields.items():
            field.refresh()
            field.set(common(name, () if field.many else ""))
        self.text.setPlainText(common("text", ""))
        kind = common("kind", "")
        self.kind.show_options(kind_options(self.library, kind))
        self.kind.set(kind or None)
        self.decade.set(common("decade", 0) or None)
        self.part.set(common("part", "") or None)
        self.decade_changed()
        self.loaded = self.values()
        n, total = len(self.current), self.pictures.count()
        if total == 1:
            text = "Merk bildet:"
        elif n == total:
            text = f"Du merker alle {total} bildene. Trykk på ett bilde for å merke bare det."
        else:
            text = f"Du merker {n} av {total} bilder."
        self.info.setText(text)

    def values(self):
        return {"kind": self.kind.value or "", "decade": self.decade.value or 0,
                "part": self.part.value or "",
                "text": tidy_text(self.text.toPlainText()),
                **{name: field.value() for name, field in self.fields.items()}}

    def save(self):
        """Save what has been changed. Untouched fields are left alone on every picture."""
        changes = {k: v for k, v in self.values().items() if v != self.loaded.get(k)}
        if "decade" in changes or "part" in changes:     # these belong together
            changes["part"] = self.part.value or ""
            changes["year"] = 0
        if not changes or not self.current:
            return True
        failed = self.library.update(self.current, **changes)
        if failed:
            self.error.setText("Noen bilder ble ikke merket. Er de åpne i et annet program?")
            self.error.show()
            return False
        self.error.hide()
        self.loaded = self.values()
        return True

    # ---- buttons ----
    def selection_changed(self):
        if self.pictures.selectedItems():
            self.save()
            self.load()

    def decade_changed(self):
        known = bool(self.decade.value)
        self.part_label.setEnabled(known)
        self.part.setEnabled(known)
        if not known:
            self.part.set(None)

    def show_step(self, step):
        self.steps.setCurrentIndex(step)
        self.back.setText("Tilbake" if step else "Hopp over")
        self.next.setText("Ferdig" if step == self.steps.count() - 1 else "Neste")

    def go_back(self):
        if self.steps.currentIndex():
            self.show_step(self.steps.currentIndex() - 1)
        else:
            self.closed.emit()

    def go_next(self):
        if self.steps.currentIndex() < self.steps.count() - 1:
            self.show_step(self.steps.currentIndex() + 1)
        elif self.save():
            self.closed.emit()


class FindPage(QWidget):
    """All the pictures, with search."""
    closed = Signal()
    edit_tags = Signal(list)

    def __init__(self, library):
        super().__init__()
        self.library = library
        self.text = QLineEdit(placeholderText="Søk etter navn, sted, tur eller noe du har skrevet", clearButtonEnabled=True)
        self.text.setMinimumHeight(50)
        self.words = QStringListModel(self)
        completer = QCompleter(self.words, self, caseSensitivity=Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.text.setCompleter(completer)
        self.period = QComboBox()
        self.period.setMinimumSize(180, 50)
        self.period.addItem("Alle år", None)
        for d in DECADES:
            self.period.addItem(f"{d}-årene", d)
        self.period.addItem("Ukjent år", 0)
        self.kind = Choice([(k, k) for k in KINDS], 3)
        self.pause = QTimer(self, interval=300, singleShot=True)
        self.pause.timeout.connect(self.search)
        self.text.textChanged.connect(lambda: self.pause.start())
        self.period.currentIndexChanged.connect(lambda: self.search())
        self.kind.changed.connect(self.search)
        self.result = QLabel()
        self.pictures = Pictures(150)
        self.pictures.itemDoubleClicked.connect(lambda _: self.open())
        self.pictures.itemSelectionChanged.connect(self.selection_changed)
        self.open_button = button("Åpne bildet", self.open, "picture", "small")
        self.tag_button = button("Endre merking", lambda: self.edit_tags.emit(self.pictures.chosen()), "tag", "small")
        self.flip_button = button("Speilvend", self.flip, "mirror", "small")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.text, 1)
        top.addWidget(self.period)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        for b in (button("Tilbake", self.closed.emit, "back", "small"), self.open_button, self.tag_button,
                  self.flip_button, button("Åpne mappen", self.open_folder, "folder", "small")):
            bottom.addWidget(b, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.kind)
        layout.addWidget(self.result)
        layout.addWidget(self.pictures, 1)
        layout.addLayout(bottom)

    def start(self, clear=True):
        self.library.refresh()
        self.words.setStringList([w for f in ("people", "place", "trip", "company", "keywords") for w in self.library.used(f)])
        self.kind.show_options(kind_options(self.library, self.kind.value or ""))
        if clear:
            for w in (self.text, self.period):
                w.blockSignals(True)
            self.text.clear()
            self.period.setCurrentIndex(0)
            self.kind.set(None)
            for w in (self.text, self.period):
                w.blockSignals(False)
        self.search()

    def search(self):
        self.pause.stop()
        found = self.library.find(tidy(self.text.text()), self.kind.value or "", self.period.currentData())
        if not found:
            text = "Fant ingen bilder."
        elif len(found) > MOST:
            text = f"Fant {len(found)} bilder. Her er de {MOST} nyeste. Søk for å finne resten."
        else:
            text = "Fant 1 bilde." if len(found) == 1 else f"Fant {len(found)} bilder."
        self.result.setText(text)
        self.pictures.show_files(found[:MOST])
        self.selection_changed()

    def selection_changed(self):
        n = len(self.pictures.selectedItems())
        self.open_button.setEnabled(n == 1)
        self.tag_button.setEnabled(n > 0)
        self.flip_button.setEnabled(n > 0)

    def flip(self):
        """Mirror the chosen pictures, and keep them chosen."""
        chosen, failed = self.pictures.chosen(), 0
        for path in chosen:
            try:
                tags.mirror(path)
            except (OSError, ValueError):
                log.exception("Could not mirror %s", path.name)
                failed += 1
        self.library.refresh()
        self.search()
        for i in range(self.pictures.count()):
            item = self.pictures.item(i)
            item.setSelected(Path(item.data(Qt.UserRole)) in chosen)
        if failed:
            self.result.setText("Noen bilder ble ikke snudd. Er de åpne i et annet program?")

    def open(self):
        for path in self.pictures.chosen()[:1]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_folder(self):
        chosen = self.pictures.chosen()
        folder = chosen[0].parent if chosen else self.library.root
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
