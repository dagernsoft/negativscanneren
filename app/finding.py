# SPDX-License-Identifier: GPL-3.0-or-later
"""Finn bilder: all the pictures with search, one picture at a time, and the books.

Everything that deletes or moves something happens at once and can be undone with Angre,
on the line at the bottom of every screen here.
"""
import logging
import time
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import QSize, QStringListModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPen, QPixmap, QImageReader
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QScrollArea, QStackedWidget,
                               QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

import tags
from bookpage import GREEN, BookPage, WritePage, count
from tagpages import DECADES, Choice, Pictures, kind_options
from tags import KINDS, tidy
from widgets import Preview, button

log = logging.getLogger("negativscanneren")
MOST = 200      # pictures shown at once


def short(text, most):
    return (text if len(text) <= most else text[:most - 1] + "…").replace("&", "&&")


def caption(t, path):
    """A few words under a small picture: where it is from, or who is in it, or the name of the file."""
    return ", ".join(w for w in (t.place, t.trip or t.period()) if w) or ", ".join(t.people) or path.stem


def read_picture(path):
    """The pixels of a saved picture, or None."""
    try:
        with Image.open(path) as image:
            return np.asarray(image.convert("RGB"))
    except (OSError, ValueError):
        log.exception("Could not show %s", path.name)
        return None


class Ticks(QStyledItemDelegate):
    """Draws a ring on every picture that can be chosen, and a tick on the chosen ones."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        view = self.parent()
        if view.selectionMode() != QAbstractItemView.MultiSelection:
            return
        chosen = view.selectionModel().isSelected(index)
        box = option.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if chosen:
            p.setPen(QPen(GREEN, 4))
            p.drawRoundedRect(box.adjusted(2, 2, -2, -2), 7, 7)
        x, y, d = box.right() - 40, box.top() + 8, 32
        p.setPen(QPen(QColor("#ffffff"), 2.5))
        p.setBrush(GREEN if chosen else QColor(0, 0, 0, 110))
        p.drawEllipse(x, y, d, d)
        if chosen:
            QIcon("icons:done-white.png").paint(p, x + 5, y + 5, d - 10, d - 10)
        p.restore()


def scroller(inside):
    area = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
    area.setWidget(inside)
    return area


class FindPage(QWidget):
    closed = Signal()
    edit_tags = Signal(list)
    shown = Signal()            # another screen came up
    help = Signal()
    PAUSE = 0.4     # seconds before a new screen takes clicks, so that a double-click counts as one

    def __init__(self, library, books, bin_):
        super().__init__()
        self.library, self.books, self.bin = library, books, bin_
        self.found = []         # the pictures in the search, the newest first
        self.current = None     # the picture that is shown large
        self.number = 0         # the book that is open
        self.to_book = []       # pictures that are on their way into a book
        self.queue, self.at = [], 0     # pictures to answer yes or no to
        self.writing = None     # where the text goes in the book, or None if it is new
        self.place = None       # new text goes in front of this, or last if None
        self.back_to = None     # what Tilbake does
        self.undo_action = None
        self.changed_at = 0.0

        self.pages = QStackedWidget()
        self.grid = self._grid_page()
        self.large = self._large_page()
        self.shelf = self._shelf_page()
        self.which = self._list_page()
        self.new = self._new_page()
        self.fill = self._list_page(scrolls=True)
        self.one = self._one_page()
        self.end = self._list_page()
        self.inside = BookPage(books)
        self.inside.changed.connect(self.change_book)
        self.inside.write.connect(self.start_writing)
        self.inside.add_pictures.connect(self.press(self.show_fill))
        self.inside.remove.connect(self.press(self.delete_book))
        self.write = WritePage()
        self.write.finished.connect(self.press(self.finish_writing))
        for page in (self.grid, self.large, self.shelf, self.which, self.new, self.fill, self.one, self.end,
                     self.inside, self.write):
            self.pages.addWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self._foot())

    # ---- building ----
    def press(self, action):
        """An action that is ignored just after the screen has changed."""
        def run(*_):
            if time.monotonic() - self.changed_at >= self.PAUSE:
                action()
        return run

    def button(self, text, action, icon=None, style="small", height=50):
        return button(text, self.press(action), icon, style, height)

    def _foot(self):
        self.back = self.button("Tilbake", lambda: self.back_to(), "back")
        self.notice = QFrame(objectName="notice")
        self.said = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.undo = self.button("Angre", self.take_back, "undo", height=42)
        row = QHBoxLayout(self.notice)
        row.setContentsMargins(16, 4, 5, 4)
        row.addWidget(self.said, 1)
        row.addWidget(self.undo)
        self.chosen_text = QLabel(alignment=Qt.AlignCenter, objectName="small")
        self.flip_button = self.button("Speilvend", self.flip_chosen, "mirror")
        self.tag_button = self.button("Endre merking", lambda: self.edit_tags.emit(self.pictures.chosen()), "tag")
        self.delete_button = self.button("Slett", lambda: self.delete(self.pictures.chosen()), "discard")
        self.put_button = self.button("Legg i en bok", lambda: self.show_which(self.pictures.chosen()), "book")
        self.multi_buttons = (self.flip_button, self.tag_button, self.delete_button, self.put_button)
        self.help_button = self.button("Hjelp", self.help.emit, "help")
        foot = QWidget()
        foot.setFixedHeight(54)
        layout = QHBoxLayout(foot)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.back)
        layout.addWidget(self.help_button)
        layout.addStretch(1)
        layout.addWidget(self.notice, 50)
        layout.addWidget(self.chosen_text, 50)
        layout.addStretch(1)
        for b in self.multi_buttons:
            layout.addWidget(b)
        return foot

    def _tabs(self, books):
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, icon, on, action in (("Alle bilder", "picture", not books, self.show_grid),
                                       ("Bøker", "book", books, self.show_shelf)):
            b = self.button(text, action, icon if not on else icon + "-white", "tab")
            b.setCheckable(True)
            b.setChecked(on)
            b.clicked.connect(lambda _=False, b=b, on=on: b.setChecked(on))
            row.addWidget(b)
            self.tabs[text, books] = b
        row.addStretch(1)
        return row

    def _grid_page(self):
        page = QWidget()
        self.tabs = {}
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
        self.pictures = Pictures(160)
        self.pictures.setItemDelegate(Ticks(self.pictures))
        self.pictures.setSelectionMode(QAbstractItemView.NoSelection)
        self.pictures.itemClicked.connect(self.open_item)
        self.pictures.itemSelectionChanged.connect(self.selection_changed)
        self.multi_button = self.button("Velg flere", lambda: self.show_grid(multi=True), "done")
        top = self._tabs(books=False)
        self.folder_button = self.button("Åpne mappen", lambda: self.open_folder(self.library.root), "folder")
        top.addWidget(self.folder_button)
        top.addWidget(self.multi_button)
        self.multi_help = self.button("Hjelp", self.help.emit, "help")      # there is no room for it below
        top.addWidget(self.multi_help)
        search = QHBoxLayout()
        search.setSpacing(12)
        search.addWidget(self.text, 1)
        search.addWidget(self.period)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addLayout(search)
        layout.addWidget(self.kind)
        layout.addWidget(self.result)
        layout.addWidget(self.pictures, 1)
        return page

    def _side(self, view, *widgets):
        """A large picture with a column of buttons beside it. None is the empty space."""
        page, panel = QWidget(), QWidget()
        panel.setFixedWidth(360)
        side = QVBoxLayout(panel)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(10)
        for w in widgets:
            if w is None:
                side.addStretch(1)
            elif isinstance(w, tuple):
                row = QHBoxLayout()
                row.setSpacing(8)
                for b in w:
                    row.addWidget(b, 1)
                side.addLayout(row)
            else:
                side.addWidget(w)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        layout.addWidget(view, 1)
        layout.addWidget(panel)
        return page

    def _large_page(self):
        self.view = Preview()
        self.name = QLabel(objectName="ask")
        self.about = QLabel(objectName="small", wordWrap=True, textFormat=Qt.PlainText)
        self.newer = self.button("Forrige", lambda: self.step(-1), "back")
        self.older = self.button("Neste", lambda: self.step(1), "forward")
        self.large_put = self.button("Legg i en bok", lambda: self.show_which([self.current]), "book-white", "next", 66)
        self.large_tag = self.button("Endre merking", lambda: self.edit_tags.emit([self.current]), "tag")
        self.large_flip = self.button("Speilvend", self.flip_current, "mirror")
        self.large_delete = self.button("Slett bildet", lambda: self.delete([self.current]), "discard")
        return self._side(
            self.view, self.name, self.about, self.large_put, self.large_tag, self.large_flip, self.large_delete,
            None, self.button("Åpne mappen", lambda: self.open_folder(self.current.parent), "folder"),
            (self.newer, self.older))

    def _one_page(self):
        self.one_view = Preview()
        self.progress = QLabel(objectName="small")
        self.bar = QProgressBar(textVisible=False)
        self.question = QLabel(objectName="ask", wordWrap=True, textFormat=Qt.PlainText)
        self.one_about = QLabel(objectName="small", wordWrap=True, textFormat=Qt.PlainText)
        self.yes = self.button("Ja, ta det med", lambda: self.answer(True), "done-white", "next", 84)
        self.no = self.button("Nei, ikke i denne boka", lambda: self.answer(False), style="wide", height=64)
        self.previous = self.button("Forrige bilde", lambda: self.show_one(self.at - 1), "back")
        side = self._side(self.one_view, self.question, self.one_about, self.yes, self.no, None, self.previous,
                          self.button("Slett bildet", lambda: self.delete([self.queue[self.at]]), "discard"))
        page = QWidget()
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(self.progress)
        top.addWidget(self.bar, 1)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(side, 1)
        return page

    def _shelf_page(self):
        page, inside = QWidget(), QWidget()
        self.cards = QGridLayout(inside)
        self.cards.setSpacing(18)
        self.cards.setContentsMargins(0, 0, 0, 0)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addLayout(self._tabs(books=True))
        layout.addWidget(scroller(inside), 1)
        return page

    def _list_page(self, scrolls=True):
        """A question with a list of buttons, made each time it is shown."""
        page, inside = QWidget(), QWidget()
        page.title = QLabel(objectName="step", alignment=Qt.AlignCenter, wordWrap=True, textFormat=Qt.PlainText)
        page.note = QLabel(objectName="message", alignment=Qt.AlignCenter, wordWrap=True)
        page.list = QVBoxLayout(inside)
        page.list.setContentsMargins(0, 0, 8, 0)
        page.list.setSpacing(10)
        box = QWidget()
        box.setFixedWidth(720)
        column = QVBoxLayout(box)
        column.setSpacing(12)
        column.addSpacing(20)
        column.addWidget(page.title)
        column.addWidget(page.note)
        column.addWidget(scroller(inside), 1)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        layout.addWidget(box)
        layout.addStretch(1)
        return page

    def _new_page(self):
        page = self._list_page()
        self.new_title = QLineEdit(placeholderText="For eksempel Turer hit og dit", maxLength=60)
        self.new_title.setMinimumHeight(62)
        self.new_title.returnPressed.connect(self.press(self.make_book))
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.new_title, 1)
        row.addWidget(self.button("Lag boka", self.make_book, "done-white", "next", 62))
        page.findChild(QScrollArea).parentWidget().layout().insertLayout(2, row)
        return page

    @staticmethod
    def empty(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                FindPage.empty(item.layout())

    def fill_list(self, page, title, note, rows):
        """Each row is a widget, or several beside each other."""
        page.title.setText(title)
        page.note.setText(note)
        page.note.setVisible(bool(note))
        self.empty(page.list)
        for row in rows:
            if isinstance(row, (list, tuple)):
                line = QHBoxLayout()
                line.setSpacing(10)
                for w in row:
                    line.addWidget(w, 1)
                page.list.addLayout(line)
            else:
                page.list.addWidget(row)
        page.list.addStretch(1)

    # ---- moving between the screens ----
    def show_page(self, page, back, text="Tilbake"):
        self.changed_at = time.monotonic()
        self.back_to = back
        self.back.setText(f"  {text}")
        self.say("")
        multi = page is self.grid and self.choosing()
        showing = [(self.help_button, bool(self.screen_name(page)) and not multi), (self.multi_help, multi),
                   *((w, multi) for w in (*self.multi_buttons, self.chosen_text))]
        # Hide before showing, because the window would grow if all of them were there at once.
        for w, on in sorted(showing, key=lambda s: s[1]):
            w.setVisible(on)
        self.pages.setCurrentWidget(page)
        self.shown.emit()

    def screen_name(self, page=None):
        """The name that this screen has in tour.py. Empty for the simple questions."""
        page = page or self.pages.currentWidget()
        if page is self.grid:
            return "multi" if self.choosing() else "grid"
        return {self.large: "large", self.shelf: "shelf", self.one: "one", self.inside: "inside"}.get(page, "")

    def say(self, text, undo=None):
        """Tell what has happened, with Angre if it can be undone."""
        self.undo_action = undo
        self.said.setText(text)
        self.undo.setVisible(undo is not None)
        self.notice.setVisible(bool(text))

    def take_back(self):
        undo, self.undo_action = self.undo_action, None
        if undo:
            undo()

    def start(self):
        """Come here from the front page."""
        self.bin.clear()
        for w in (self.text, self.period):
            w.blockSignals(True)
        self.text.clear()
        self.period.setCurrentIndex(0)
        self.kind.set(None)
        for w in (self.text, self.period):
            w.blockSignals(False)
        self.refresh()
        self.show_grid()

    def resume(self):
        """Come back after changing the tags."""
        self.refresh()
        if self.pages.currentWidget() is self.large:
            self.search()
            self.show_large(self.current)
        else:
            self.show_grid()

    def leave(self):
        """Keep a text that is being written when the app is closed."""
        if self.pages.currentWidget() is self.write:
            self.finish_writing()

    def refresh(self):
        self.library.refresh()
        self.words.setStringList([w for f in ("people", "place", "trip", "company", "keywords")
                                  for w in self.library.used(f)])
        self.kind.show_options(kind_options(self.library, self.kind.value or ""))

    # ---- all the pictures ----
    def choosing(self):
        return self.pictures.selectionMode() == QAbstractItemView.MultiSelection

    def show_grid(self, multi=False):
        self.pictures.clearSelection()
        self.pictures.setSelectionMode(QAbstractItemView.MultiSelection if multi else QAbstractItemView.NoSelection)
        self.multi_button.setVisible(not multi)
        self.search()
        if multi:
            self.show_page(self.grid, self.show_grid, "Avbryt")
        else:
            self.show_page(self.grid, self.closed.emit, "Til forsiden")

    def search(self):
        self.pause.stop()
        self.found = self.library.find(tidy(self.text.text()), self.kind.value or "", self.period.currentData())
        n = len(self.found)
        if not n:
            text = "Fant ingen bilder."
        elif n > MOST:
            text = f"Fant {n} bilder. Her er de {MOST} nyeste. Søk for å finne resten."
        else:
            text = f"Fant {count(n)}."
        self.result.setText(text)
        # Chosen pictures stay chosen in a new search, and come first, so that they are always seen.
        chosen = self.pictures.chosen() if self.choosing() else []
        shown = self.found[:MOST]
        self.pictures.blockSignals(True)
        self.pictures.show_files([p for p in chosen if p not in shown] + shown,
                                 lambda p: caption(self.library.tags(p), p))
        for i in range(self.pictures.count()):
            item = self.pictures.item(i)
            item.setToolTip(Path(item.data(Qt.UserRole)).stem)
            item.setSelected(Path(item.data(Qt.UserRole)) in chosen)
        self.pictures.blockSignals(False)
        self.selection_changed()

    def selection_changed(self):
        n = len(self.pictures.selectedItems())
        self.chosen_text.setText(f"{count(n)} valgt" if n else "Trykk på bildene du vil velge")
        for b in self.multi_buttons:
            b.setEnabled(n > 0)

    def open_item(self, item):
        if not self.choosing():
            self.press(lambda: self.show_large(Path(item.data(Qt.UserRole))))()

    def open_folder(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def flip_chosen(self):
        """Mirror the chosen pictures, and keep them chosen."""
        failed = self.flip(self.pictures.chosen())
        self.search()
        if failed:
            self.result.setText("Noen bilder ble ikke snudd. Er de åpne i et annet program?")

    def flip(self, paths):
        failed = 0
        for path in paths:
            try:
                tags.mirror(path)
            except (OSError, ValueError):
                log.exception("Could not mirror %s", path.name)
                failed += 1
        self.library.refresh()
        return failed

    # ---- one picture ----
    def describe(self, path):
        t = self.library.tags(path)
        lines = [", ".join(t.people), ", ".join(w for w in (t.place, t.trip) if w),
                 ", ".join(w for w in (t.period(), t.kind) if w), short(t.text, 150).replace("&&", "&")]
        return "\n".join(line for line in lines if line)

    @staticmethod
    def show_picture(view, path):
        picture = read_picture(path)
        if picture is None:
            view.clear("Bildet kan ikke vises.")
        else:
            view.show_picture(picture, 0, 0, False)

    def show_large(self, path):
        self.current = path
        self.show_picture(self.view, path)
        self.name.setText(path.stem)
        books = [f"«{b['title']}»" for b in self.books.having(path)]
        self.about.setText("\n".join(filter(None, (
            self.describe(path), "Ligger i " + " og ".join(books) if books else "Ikke i noen bok ennå"))))
        at = self.found.index(path) if path in self.found else None
        self.newer.setEnabled(bool(at))
        self.older.setEnabled(at is not None and at < len(self.found) - 1)
        self.show_page(self.large, self.show_grid, "Alle bilder")

    def step(self, way):
        self.show_large(self.found[self.found.index(self.current) + way])
        self.changed_at = 0.0       # so that he can look through them quickly

    def flip_current(self):
        failed = self.flip([self.current])
        self.show_large(self.current)
        if failed:
            self.say("Bildet ble ikke snudd. Er det åpent i et annet program?")

    # ---- deleting ----
    def delete(self, paths):
        page, before, queue, at = self.pages.currentWidget(), self.books.copy(), list(self.queue), self.at
        in_books = any(self.books.having(p) for p in paths)
        gone = self.bin.delete(paths)
        if gone:
            self.books.change(lambda: self.books.take_out(gone))
            self.library.refresh()
        current, place = self.current, self.found.index(self.current) if self.current in self.found else 0
        if page is self.large:
            self.search()
            if self.current in gone and self.found:
                self.show_large(self.found[min(place, len(self.found) - 1)])
            elif self.current in gone:
                self.show_grid()
        elif page is self.one:
            self.queue = [p for p in self.queue if p not in gone]
            self.show_one(self.at)
        else:
            self.show_grid()

        def undo():
            back = self.bin.undo()
            self.books.restore(before)
            self.library.refresh()
            if page is self.large:
                self.search()
                self.show_large(current) if current.exists() else self.show_grid()
            elif page is self.one:
                self.queue = queue
                self.show_one(at)
            else:
                self.show_grid()
            self.say(("Bildet er tilbake." if len(gone) == 1 else "Bildene er tilbake.") if back
                     else "Noen bilder kom ikke tilbake. Du finner dem i papirkurven i Windows.")

        if not gone:
            self.say("Ble ikke slettet. Er bildet åpent i et annet program?")
            return
        text = "Bildet er slettet" if len(gone) == 1 else f"{count(len(gone))} er slettet"
        if len(gone) < len(paths):
            text += f", men {len(paths) - len(gone)} ble ikke det"
        self.say(f"{text}. Ligger i papirkurven." + (" Også borte fra boka." if in_books else ""), undo)

    # ---- the books ----
    def book(self):
        return self.books.books[self.number]

    def failed(self):
        self.say("Ble ikke lagret. Er disken full, eller er mappen Bilder sperret?")

    def show_shelf(self):
        self.empty(self.cards)
        self.book_cards = []
        width, columns = 245, max(3, (self.width() + 10) // 265)
        for n, book in enumerate(self.books.books):
            pictures = self.books.pictures(book)
            b = QToolButton(objectName="book", toolButtonStyle=Qt.ToolButtonTextUnderIcon, iconSize=QSize(210, 140))
            b.setText(f"{short(book['title'], 20)}\n{count(len(pictures))}" + (", ferdig sortert" if book["done"] else ""))
            b.setToolTip(book["title"])
            b.setIcon(self.cover(pictures[0]) if pictures else QIcon("icons:book.png"))
            b.setFixedSize(width, 240)
            b.clicked.connect(self.press(lambda n=n: self.show_book(n)))
            self.cards.addWidget(b, n // columns, n % columns)
            self.book_cards.append(b)
        b = QToolButton(objectName="book", text="Ny bok", icon=QIcon("icons:plus.png"), iconSize=QSize(40, 40),
                        toolButtonStyle=Qt.ToolButtonTextUnderIcon)
        b.setFixedSize(width, 240)
        b.clicked.connect(self.press(lambda: self.show_new([])))
        self.new_card = b
        n = len(self.books.books)
        self.cards.addWidget(b, n // columns, n % columns)
        self.cards.setColumnStretch(columns, 1)
        self.cards.setRowStretch(n // columns + 1, 1)
        self.show_page(self.shelf, self.closed.emit, "Til forsiden")

    @staticmethod
    def cover(path):
        reader = QImageReader(str(path))
        reader.setScaledSize(reader.size().scaled(QSize(210, 140), Qt.KeepAspectRatio))
        return QIcon(QPixmap.fromImage(reader.read()))

    def show_book(self, number, picked=None):
        self.number = number
        self.inside.show_book(self.book(), picked)
        self.show_page(self.inside, self.show_shelf, "Alle bøkene")

    def change_book(self, text, how, picked):
        """A change inside the book that is open."""
        before, was = self.books.copy(), self.inside.view.picked
        worked = self.books.change(how)
        self.show_book(self.number, picked if worked else was)
        self.changed_at = 0.0
        if not worked:
            self.failed()
        elif text:
            self.say(text, lambda: self.restore(before, was))

    def restore(self, before, picked=None):
        worked = self.books.restore(before)
        self.show_book(self.number, picked)
        self.say("Endringen er angret.") if worked else self.failed()

    def delete_book(self):
        before, number, title = self.books.copy(), self.number, self.book()["title"]
        if not self.books.change(lambda: self.books.books.pop(number)):
            self.failed()
            return

        def undo():
            self.number = number
            self.restore(before)

        self.show_shelf()
        self.say(f"Boka «{title}» er slettet. Bildene er ikke slettet.", undo)

    # ---- putting pictures in a book ----
    def show_which(self, paths):
        """Which book should these pictures go in?"""
        self.to_book = sorted(paths)
        if not self.books.books:
            self.show_new(self.to_book)
            return
        rows = [self.button(short(b["title"], 45), lambda n=n: self.put(n), "book", "wide", 60)
                for n, b in enumerate(self.books.books)]
        self.fill_list(self.which, "Hvilken bok?", "Et bilde kan ligge i flere bøker.",
                       [*rows, self.button("Ny bok", lambda: self.show_new(self.to_book), "plus", "wide", 60)])
        self.show_page(self.which, self.leave_which)

    def leave_which(self):
        if self.choosing():     # back to the same chosen pictures
            self.show_page(self.grid, self.show_grid, "Avbryt")
        else:
            self.show_large(self.current)

    def put(self, number):
        paths, before, book = self.to_book, self.books.copy(), self.books.books[number]
        new = [p for p in paths if book not in self.books.having(p)]
        worked = self.books.change(lambda: self.books.put(book, paths))

        def show():
            self.show_grid() if self.choosing() or self.current not in paths else self.show_large(self.current)

        def undo():
            worked = self.books.restore(before)
            show()
            self.say("Endringen er angret.") if worked else self.failed()

        show()
        if not worked:
            self.failed()
        elif not new:
            self.say(f"Ligger allerede i «{book['title']}».")
        else:
            self.say(f"{'Bildet' if len(new) == 1 else count(len(new))} er lagt i «{book['title']}».", undo)

    def show_new(self, paths):
        """A new book, for these pictures, or for a trip."""
        self.to_book = paths
        self.new_title.clear()
        rows = []
        if not paths:
            taken = {b["title"].casefold() for b in self.books.books}
            trips = [t for t in self.library.used("trip") if t.casefold() not in taken]
            if trips:
                rows.append(QLabel("Eller lag en bok om en tur:", objectName="message", alignment=Qt.AlignCenter))
            rows += [self.button(f"{short(t, 40)}, {count(len(self.tagged(trip=t)))}", lambda t=t: self.make_book(t),
                                 style="wide", height=58) for t in trips]
        self.fill_list(self.new, "Hva skal boka hete?", "", rows)
        self.show_page(self.new, (lambda: self.show_which(paths)) if paths and self.books.books
                       else self.leave_which if paths else self.show_shelf)
        self.new_title.setFocus()

    def make_book(self, trip=""):
        title = trip or " ".join(self.new_title.text().split())
        if not title:
            self.new_title.setFocus()
            return
        if title.casefold() in {b["title"].casefold() for b in self.books.books}:
            self.say("Du har allerede en bok som heter det.")
            return
        book = {"title": title, "done": False, "items": [], "no": []}
        if not self.books.change(lambda: (self.books.books.append(book), self.books.put(book, self.to_book))):
            self.failed()
            return
        self.number = len(self.books.books) - 1
        if self.to_book:
            self.show_book(self.number)
        elif trip:
            self.start_looking(self.left(self.tagged(trip=trip)))
        else:
            self.show_fill()

    # ---- filling a book, one picture at a time ----
    def tagged(self, **wanted):
        """Pictures with exactly these tags, the oldest scan first."""
        return [p for p in reversed(self.library.find())
                if all(getattr(self.library.tags(p), k) == v for k, v in wanted.items())]

    def left(self, paths):
        """The ones he has not answered for this book."""
        book = self.book()
        seen = {i["picture"] for i in book["items"] if "picture" in i} | set(book["no"])
        return [p for p in paths if self.books.key(p) not in seen]

    def show_fill(self):
        self.library.refresh()
        book, every = self.book(), self.left(self.tagged())
        rows = []

        def group(title, choices):
            buttons = [self.button(f"{short(text, 26)}, {count(len(paths))}", lambda p=paths: self.start_looking(p),
                                   style="wide", height=56) for text, paths in choices if paths]
            if buttons:
                rows.append(QLabel(title, objectName="small"))
                if len(buttons) % 2:
                    buttons.append(QWidget())
                rows.extend(zip(buttons[::2], buttons[1::2]))

        def by(field, texts):
            found = {}
            for p in every:
                found.setdefault(getattr(self.library.tags(p), field), []).append(p)
            return [(text, found.get(value, [])) for value, text in texts]

        if every:
            rows.append(self.button(f"Alle, {count(len(every))}", lambda: self.start_looking(every), style="wide", height=56))
        group("En tur", by("trip", [(t, t) for t in self.library.used("trip")]))
        group("Hva slags bilde", by("kind", [(k, k) for k in self.library.used("kind")]))
        group("Når", by("decade", [(d, f"{d}-årene") for d in DECADES]))
        refused = [p for p in self.tagged() if self.books.key(p) in book["no"]]
        if refused:
            rows.append(QLabel("Ombestemt deg?", objectName="small"))
            rows.append(self.button(f"Se på nytt det du sa nei til, {count(len(refused))}",
                                    lambda: self.start_looking(refused), style="wide", height=56))
        self.fill_list(self.fill, f"Finn bilder til «{book['title']}»",
                       "Hvilke bilder vil du se gjennom?" if every else "Du har sett på alle bildene til denne boka.", rows)
        self.show_page(self.fill, lambda: self.show_book(self.number), "Til boka")

    def start_looking(self, paths):
        self.queue = list(paths)
        self.show_one(0)

    def show_one(self, at):
        self.at = at
        if at >= len(self.queue):
            self.fill_list(self.end, "Du har sett gjennom alle", f"Boka har nå {count(len(self.books.pictures(self.book())))}.",
                           [self.button("Åpne boka", lambda: self.show_book(self.number), "book-white", "next", 84),
                            self.button("Finn flere bilder", self.show_fill, style="wide", height=60)])
            self.show_page(self.end, (lambda: self.show_one(at - 1)) if at else self.show_fill, "Forrige bilde" if at else "Tilbake")
            return
        path, book = self.queue[at], self.book()
        self.show_picture(self.one_view, path)
        self.progress.setText(f"Bilde {at + 1} av {len(self.queue)}")
        self.bar.setRange(0, len(self.queue))
        self.bar.setValue(at)
        self.question.setText(f"Skal bildet med i «{book['title']}»?")
        answered = "Du svarte ja." if book in self.books.having(path) else \
            "Du svarte nei." if self.books.key(path) in book["no"] else ""
        self.one_about.setText("\n".join(filter(None, (self.describe(path) or path.stem, answered))))
        self.previous.setEnabled(at > 0)
        self.show_page(self.one, self.show_fill, "Ta en pause")

    def answer(self, yes):
        path, before, at, book = self.queue[self.at], self.books.copy(), self.at, self.book()
        if not self.books.change(lambda: self.books.put(book, [path]) if yes else self.books.say_no(book, path)):
            self.failed()
            return

        def undo():
            worked = self.books.restore(before)
            self.show_one(at)
            None if worked else self.failed()

        self.show_one(at + 1)
        self.say("Lagt i boka." if yes else "Ikke med i boka. Bildet er ikke slettet.", undo)

    # ---- writing ----
    def start_writing(self, kind, number, text=None):
        """Write something new in front of what is chosen, or change what is there."""
        self.writing, self.place = number, self.inside.view.picked
        if text is None:
            text = self.book()["title"] if kind == "title" else "" if number is None else self.book()["items"][number][kind]
        self.write.start(kind, text)
        self.show_page(self.write, self.stop_writing, "Avbryt")
        self.changed_at = 0.0

    def stop_writing(self):
        kind, number, place, text = self.write.kind, self.writing, self.place, self.write.value()
        old = self.book()["title"] if kind == "title" else "" if number is None else self.book()["items"][number][kind]
        self.show_book(self.number, place)
        if text and text != old.strip():
            def undo():
                self.inside.view.pick(place)
                self.start_writing(kind, number, text)
            self.say("Det du skrev, ble ikke lagret.", undo)

    def finish_writing(self):
        kind, number, place, text = self.write.kind, self.writing, self.place, self.write.value()
        if not text:
            self.show_book(self.number, place)
            return
        before, book = self.books.copy(), self.book()
        items = book["items"]
        at = number if number is not None else len(items) if place is None else place

        def how():
            if kind == "title":
                book["title"] = text
            elif number is None:
                items.insert(at, {kind: text})
            else:
                items[number][kind] = text

        if not self.books.change(how):
            self.failed()       # the text is still on the screen
            return
        self.show_book(self.number, None if kind == "title" else at)
        self.say("Lagret.", lambda: self.restore(before, place))
