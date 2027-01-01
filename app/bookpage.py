# SPDX-License-Identifier: GPL-3.0-or-later
"""The screen inside a book: the order of the pictures, with chapters and stories between them."""
from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidgetItem,
                               QPlainTextEdit, QStackedLayout, QStyledItemDelegate, QVBoxLayout, QWidget)

from tagpages import Pictures
from widgets import button

NUMBER = Qt.UserRole + 1    # where it is in the book
ITEM = Qt.UserRole + 2
WIDTH, HEIGHT, GAP = 176, 150, 10
GREEN = QColor("#1f7a3f")


def count(n):
    return "1 bilde" if n == 1 else f"{n} bilder"


class Drawer(QStyledItemDelegate):
    """Draws pictures, stories as small notes, and chapters as headings over the whole width."""

    def sizeHint(self, option, index):
        view = self.parent()
        if "chapter" in index.data(ITEM):
            return QSize(max(WIDTH, view.viewport().width() - 2 * GAP), 58)
        return QSize(WIDTH, HEIGHT)

    def paint(self, p, option, index):
        item, box = index.data(ITEM), option.rect.adjusted(4, 4, -4, -4)
        chosen = index.row() == self.parent().currentRow() and index.data(NUMBER) == self.parent().picked
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        font = QFont(option.font)
        if "chapter" in item:
            font.setPixelSize(24)
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            p.setPen(QColor("#1a1a1a"))
            p.drawText(box.adjusted(4, 0, -4, -4), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(item["chapter"], Qt.ElideRight, box.width() - 8))
            p.setPen(QPen(QColor("#1a1a1a"), 2))
            p.drawLine(box.bottomLeft(), box.bottomRight())
        elif "story" in item:
            p.setPen(QPen(QColor("#b5b5b5"), 1))
            p.setBrush(QColor("#fffbe9"))
            p.drawRoundedRect(box, 6, 6)
            font.setPixelSize(16)
            p.setFont(font)
            p.setPen(QColor("#1a1a1a"))
            inside = box.adjusted(10, 8, -10, -8)
            p.setClipRect(inside)
            p.drawText(inside, Qt.TextWordWrap | Qt.AlignTop | Qt.AlignLeft, self.start(p, item["story"], inside))
            p.setClipping(False)
        else:
            picture = index.data(Qt.DecorationRole)
            pixmap = picture.pixmap(QSize(box.width(), box.height()))
            size = pixmap.deviceIndependentSize().toSize()
            place = QRect(box.center().x() - size.width() // 2, box.center().y() - size.height() // 2,
                          size.width(), size.height())
            p.drawPixmap(place, pixmap)
        if chosen:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(GREEN, 4))
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 7, 7)
        p.restore()

    @staticmethod
    def start(p, text, box):
        """As many of the first words as there is room for."""
        words, fits = text[:400].split(), lambda t: p.fontMetrics().boundingRect(
            QRect(0, 0, box.width(), 10000), int(Qt.TextWordWrap), t).height() <= box.height()
        if len(text) <= 400 and fits(" ".join(words)):
            return " ".join(words)
        while len(words) > 1 and not fits(" ".join(words) + " …"):
            words.pop()
        return " ".join(words) + " …"


class BookView(Pictures):
    """What is in the book, in order. Things can be dragged to another place."""
    moved = Signal(int, int)        # from and to, counted in the whole book
    chosen_changed = Signal()

    def __init__(self):
        super().__init__(WIDTH)
        self.picked = None
        self.setViewMode(QListView.ListMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setGridSize(QSize())
        self.setUniformItemSizes(False)
        self.setSpacing(GAP // 2)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)   # so that the width stays the same
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setItemDelegate(Drawer(self))
        self.itemClicked.connect(lambda i: self.pick(None if i.data(NUMBER) == self.picked else i.data(NUMBER)))

    def show_book(self, books, book, picked=None):
        at = self.verticalScrollBar().value()
        self.clear()
        self.waiting = []
        for n, item in enumerate(book["items"]):
            row = QListWidgetItem()
            if "picture" in item:
                path = books.path(item)
                if not path.is_file():      # deleted outside the app. Its place is kept, in case it returns
                    continue
                row.setIcon(self.blank)
                row.setData(Qt.UserRole, str(path))
                row.setToolTip(path.stem)
                self.waiting.append(row)
            row.setData(NUMBER, n)
            row.setData(ITEM, item)
            self.addItem(row)
        self.waiting.reverse()
        self.timer.start()
        self.pick(picked)
        self.doItemsLayout()
        self.verticalScrollBar().setValue(at)
        if self.currentRow() >= 0:
            self.scrollToItem(self.currentItem())

    def pick(self, number):
        row = next((r for r in range(self.count()) if self.item(r).data(NUMBER) == number), -1)
        self.picked = number if row >= 0 else None
        self.setCurrentRow(row)
        self.viewport().update()
        self.chosen_changed.emit()

    def neighbour(self, step):
        """The number of the thing before or after the picked one. None at the ends."""
        row = self.currentRow() + step
        return self.item(row).data(NUMBER) if self.picked is not None and 0 <= row < self.count() else None

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if self.currentItem() and self.currentItem().data(NUMBER) != self.picked:
            self.pick(self.currentItem().data(NUMBER))

    def dropEvent(self, event):
        """Only tell where it should go. The book is changed first, and then shown again."""
        event.setDropAction(Qt.IgnoreAction)
        event.accept()
        source = self.currentItem()
        at = event.position().toPoint()
        target = self.itemAt(at)
        if event.source() is not self or source is None:
            return
        start = source.data(NUMBER)
        if target is None:          # beside or below everything: last on that line, or last in the book
            before = [r for r in range(self.count()) if self._reached(self.visualItemRect(self.item(r)), at)]
            end = self.item(before[-1]).data(NUMBER) + 1 if before else 0
        else:
            box = self.visualItemRect(target)
            later = at.y() > box.center().y() if "chapter" in target.data(ITEM) else at.x() > box.center().x()
            end = target.data(NUMBER) + later
        end -= end > start          # it leaves its old place first
        if end != start:
            self.moved.emit(start, end)

    @staticmethod
    def _reached(box, at):
        return box.bottom() < at.y() or box.top() <= at.y() and box.left() <= at.x()


class BookPage(QWidget):
    """One book. It asks the page around it to do the changes, so that they can be undone."""
    changed = Signal(str, object, object)       # text, what to do, and what is chosen afterwards
    write = Signal(str, object)                 # "chapter", "story" or "title", and a number if it is there already
    add_pictures = Signal()
    remove = Signal()

    def __init__(self, books):
        super().__init__()
        self.books, self.book = books, None
        self.title = QLabel(objectName="step", textFormat=Qt.PlainText)
        self.size = QLabel(objectName="small")
        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.size)
        self.view = BookView()
        self.view.chosen_changed.connect(self.show_choice)
        self.view.moved.connect(self.move)
        self.empty = QLabel("Boka er tom. Trykk «Legg til bilder».", objectName="message", alignment=Qt.AlignCenter)
        left = QStackedLayout()
        left.addWidget(self.view)
        left.addWidget(self.empty)
        self.left = left

        self.what = QLabel(objectName="ask")
        self.help = QLabel("Trykk på et bilde for å flytte det eller ta det ut. Du kan også dra det dit du vil.",
                           objectName="small", wordWrap=True)
        self.earlier = button("Flytt fram", lambda: self.step(-1), "back", "small")
        self.later = button("Flytt bak", lambda: self.step(1), "forward", "small")
        self.edit = button("Endre teksten", self.edit_text, "pen", "small")
        self.out = button("Ta ut av boka", self.take_out, "minus", "small")
        self.before = QLabel("Sett inn foran:", objectName="small")
        self.story = button("Skriv en historie", lambda: self.write.emit("story", None), "pen")
        self.chapter = button("Nytt kapittel", lambda: self.write.emit("chapter", None), "plus")
        self.rename = button("Endre navn", lambda: self.write.emit("title", None), "pen", "small")
        self.delete = button("Slett boka", self.remove.emit, "discard", "small")
        self.add = button("Legg til bilder", self.add_pictures.emit, "plus")
        self.done = button("Ferdig sortert", self.switch_done, "done-white", "next", 70)
        self.again = button("Sorter videre", self.switch_done)
        side = QVBoxLayout()
        side.setSpacing(9)

        def pair(*widgets):
            row = QHBoxLayout()
            row.setSpacing(8)
            for w in widgets:
                row.addWidget(w, 1)
            side.addLayout(row)

        side.addWidget(self.what)
        side.addWidget(self.help)
        pair(self.earlier, self.later)
        for w in (self.edit, self.out, self.before, self.story, self.chapter):
            side.addWidget(w)
        side.addStretch(1)
        pair(self.rename, self.delete)
        for w in (self.add, self.done, self.again):
            side.addWidget(w)
        panel = QWidget()
        panel.setFixedWidth(350)
        side.setContentsMargins(0, 0, 0, 0)
        panel.setLayout(side)
        middle = QHBoxLayout()
        middle.setSpacing(20)
        middle.addLayout(left, 1)
        middle.addWidget(panel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addLayout(middle, 1)
        # Never all of them at once. Without this, the window would be made taller than the screen.
        for w in (self.what, self.earlier, self.later, self.edit, self.out, self.before, self.again):
            w.hide()

    def show_book(self, book, picked=None):
        self.book = book
        self.size.setText(count(len(self.books.pictures(book))))
        self.title.setText(self.title.fontMetrics().elidedText(book["title"], Qt.ElideRight, 850))
        self.title.setToolTip(book["title"])
        self.view.show_book(self.books, book, picked)
        self.left.setCurrentWidget(self.view if self.view.count() else self.empty)
        self.done.setVisible(not book["done"])
        self.again.setVisible(book["done"])

    def show_choice(self):
        n = self.view.picked
        item = self.book["items"][n] if n is not None else {}
        self.what.setText("Kapittel" if "chapter" in item else "Historie" if "story" in item else "Bilde")
        for w in (self.what, self.earlier, self.later, self.out, self.before):
            w.setVisible(n is not None)
        self.edit.setVisible(n is not None and "picture" not in item)
        for w in (self.help, self.rename, self.delete):
            w.setVisible(n is None)
        self.help.setVisible(n is None and self.view.count() > 0)
        self.earlier.setEnabled(self.view.neighbour(-1) is not None)
        self.later.setEnabled(self.view.neighbour(1) is not None)

    def step(self, way):
        to = self.view.neighbour(way)
        if to is not None:
            self.move(self.view.picked, to)

    def move(self, start, end):
        items = self.book["items"]
        self.changed.emit("Flyttet.", lambda: items.insert(end, items.pop(start)), end)

    def take_out(self):
        n, items = self.view.picked, self.book["items"]
        if n is not None:
            self.changed.emit("Tatt ut av boka. Bildet er ikke slettet." if "picture" in items[n] else "Tatt ut av boka.",
                              lambda: items.pop(n), None)

    def edit_text(self):
        n = self.view.picked
        if n is not None:
            self.write.emit("chapter" if "chapter" in self.book["items"][n] else "story", n)

    def switch_done(self):
        done = not self.book["done"]
        self.changed.emit("Boka er merket som ferdig sortert." if done else "", lambda: self.book.update(done=done),
                          self.view.picked)


class WritePage(QWidget):
    """One thing to write: a story, or the name of a chapter or a book."""
    finished = Signal()
    TITLES = {"story": "Fortell historien", "chapter": "Hva skal kapittelet hete?", "title": "Hva skal boka hete?"}

    def __init__(self):
        super().__init__()
        self.kind = "story"
        self.title = QLabel(objectName="step", alignment=Qt.AlignCenter)
        self.line = QLineEdit(maxLength=60)
        self.line.setMinimumHeight(64)
        self.line.returnPressed.connect(self.finished)
        self.text = QPlainTextEdit(placeholderText="Hva skjedde? Hvem var med? Hva husker du best?",
                                   tabChangesFocus=True)
        self.text.setStyleSheet("font-size: 23px; padding: 10px;")
        self.go = button("Ferdig", self.finished.emit, "done-white", "next", 76)
        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.addStretch(1)
        layout.addWidget(self.title)
        layout.addWidget(self.line)
        layout.addWidget(self.text, 12)
        layout.addWidget(self.go)
        layout.addStretch(1)
        box = QWidget()
        box.setMaximumWidth(860)
        box.setLayout(layout)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(box, 12)
        row.addStretch(1)

    def start(self, kind, text=""):
        self.kind = kind
        self.title.setText(self.TITLES[kind])
        self.text.setVisible(kind == "story")
        self.line.setVisible(kind != "story")
        self.text.setPlainText(text)
        self.line.setText(text)

    def showEvent(self, event):
        (self.text if self.kind == "story" else self.line).setFocus()

    def value(self):
        """Without spaces at the ends. A story keeps its lines."""
        text = self.text.toPlainText() if self.kind == "story" else self.line.text()
        return "".join(c for c in text if c.isprintable() or c == "\n").strip()
