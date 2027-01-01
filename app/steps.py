# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings that show what to do next, and the pages that ask for one thing at a time."""
import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from widgets import GREEN, WARM, GoButton, button

LIT = "#4cc273"


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def put_picture(p, rect, pixmap, radius=3):
    """Fill rect with the middle of a picture."""
    w, h = pixmap.width(), pixmap.height()
    scale = max(rect.width() / w, rect.height() / h)
    sw, sh = rect.width() / scale, rect.height() / scale
    p.save()
    p.setClipPath(rounded(rect, radius), Qt.IntersectClip)
    p.drawPixmap(rect, pixmap, QRectF((w - sw) / 2, (h - sh) / 2, sw, sh))
    p.restore()


def put_tick(p, middle, size):
    p.setPen(QPen(Qt.white, size * 0.17))
    p.setBrush(QColor(GREEN))
    p.drawEllipse(middle, size, size)
    p.setPen(QPen(Qt.white, size * 0.26, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline([middle + QPointF(x * size, y * size) for x, y in ((-.42, .02), (-.1, .36), (.46, -.32))])


def put_text(p, rect, text, size, colour="#1a1a1a", bold=True):
    font = p.font()
    font.setPixelSize(int(size))
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor(colour))
    p.drawText(rect, Qt.AlignCenter, text)


class RowBar(QWidget):
    """A box for each picture in the cassette: saved, next, or still to come."""
    W, H, GAP = 96, 70, 10

    def __init__(self):
        super().__init__()
        self.show_row({}, 1, 4)

    def show_row(self, row, slot, length):
        self.row, self.slot, self.length = row, slot, length
        self.setFixedSize(length * (self.W + self.GAP) - self.GAP, self.H)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for n in range(1, self.length + 1):
            r = QRectF((n - 1) * (self.W + self.GAP), 0, self.W, self.H).adjusted(2, 2, -2, -2)
            picture = self.row.get(n)
            if picture:
                put_picture(p, r, picture, 8)
                p.setPen(QPen(QColor(GREEN), 3))
                p.setBrush(Qt.NoBrush)
                p.drawPath(rounded(r, 8))
                put_tick(p, r.bottomRight() - QPointF(16, 16), 12)
            else:
                now = n == self.slot and n not in self.row
                p.setPen(QPen(QColor(WARM), 3) if now else QPen(QColor("#b0b0b0"), 2, Qt.DashLine))
                p.setBrush(QColor("#fff3ec") if now else Qt.white)
                p.drawPath(rounded(r, 8))
                put_text(p, r, "–" if n in self.row else str(n), 25, "#1a1a1a" if now else "#767676")
        p.end()


class Moving(QWidget):
    """A drawing that moves while it is showing."""

    def __init__(self):
        super().__init__()
        self.at = None          # fixed time in seconds, for tests
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.update)

    def now(self):
        return self.at if self.at is not None else self.clock.elapsed() / 1000

    def showEvent(self, event):
        self.clock.start()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()


class Cassette(Moving):
    """The scanner from the front, and the cassette being moved to the right place."""
    WIDTH, HEIGHT = 1330, 396       # the drawing is made in these units, and scaled to fit
    MIDDLE, TOP = 600, 150
    SECONDS = {"insert": 4.5, "move": 4.2, "new": 8.5}
    CLICK = "Du kjenner et lite klikk når den står riktig."

    def __init__(self):
        super().__init__()
        self.setMinimumSize(560, 170)
        self.show_move("insert", {}, 1, 4, True)

    def show_move(self, kind, row, slot, length, film, strip=False):
        """kind is insert, move (to slot from the one before) or new (change the film).

        strip is for slides that lie in the cassette with six places, as film without mounts."""
        self.kind, self.row, self.slot, self.length, self.film = kind, dict(row), slot, length, film
        self.strip = film or strip
        self.places = 6 if self.strip else 4
        self.pitch = 100 if self.strip else 122
        self.clock.start()
        self.update()

    def pose(self, t):
        """Where things are t seconds into the loop."""
        out = 190 + self.pitch / 2 - 50         # all the way out of the scanner
        at = lambda n: -(n - 1) * self.pitch
        now = dict(x=0.0, push=0, click=False, lift=0.0, seen=1.0, row=self.row, slot=self.slot,
                   length=self.length, text="")
        if self.kind == "insert":
            now.update(x=(out + 40) * (1 - ease((t - .5) / 2)), push=-1 if .3 < t < 2.5 else 0, click=t > 2.5)
            now["text"] = self.CLICK if now["click"] else "Skyv forsiktig."
        elif self.kind == "move":
            now.update(x=at(self.slot - 1) - self.pitch * ease((t - .7) / 1.4),
                       push=-1 if .4 < t < 2.1 else 0, click=t > 2.1)
            now["text"] = self.CLICK if now["click"] else "Skyv den ett hakk videre."
        elif t < 2:
            start = at(self.slot)
            now.update(x=start + (out - start) * ease((t - .4) / 1.5), push=1 if .2 < t < 1.9 else 0, slot=0,
                       text="1. Dra kassetten ut.")
        elif t < 5:
            away = ease((t - 2.2) / .9) if t < 3.4 else 1 - ease((t - 3.5) / .9)
            now.update(x=out, lift=-150 * away, seen=1 - away, slot=0,
                       text="2. Bytt til en ny rad." if self.film else "2. Bytt til nye lysbilder.")
        else:
            now.update(x=out * (1 - ease((t - 5.1) / 1.4)), slot=1, push=-1 if t < 6.5 else 0, click=t > 6.5,
                       text="3. Skyv den inn til bilde 1.")
        if self.kind == "new" and t >= 3.4:
            now.update(row={}, length=4)
        return now

    def centre(self, n):
        return (n - 1) * self.pitch

    def _tray(self, p):
        left, right = self.centre(1) - self.pitch / 2, self.centre(self.places) + self.pitch / 2
        p.setPen(QPen(QColor("#6a6a6a"), 2))
        p.setBrush(QColor("#c9c9c6"))
        p.drawPath(rounded(QRectF(left - 22, self.TOP - 26, right - left + 44, 118), 10))
        p.fillRect(QRectF(left, self.TOP - 12, right - left, 90), QColor("#efefec"))
        p.setPen(QPen(QColor("#a5a5a5"), 1))
        p.setBrush(QColor("#fafafa"))
        for n in range(1, self.places + 1):
            p.drawPath(rounded(QRectF(self.centre(n) - 45, self.TOP, 90, 66), 3))
        end = right + 11
        p.setPen(QPen(QColor("#6a6a6a"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(end, self.TOP + 8), QPointF(end, self.TOP + 58))

    def _pictures(self, p, now):
        half = self.pitch / 2
        for n in range(1, now["length"] + 1):
            x = self.centre(n)
            if self.strip:
                p.fillRect(QRectF(x - half, self.TOP - 12, self.pitch, 90), QColor("#6b4a35"))
                p.setPen(QPen(Qt.white, 4))
                for k in range(5):
                    for y in (-6.5, 72.5):
                        p.drawLine(QPointF(x - half + 6 + 20 * k, self.TOP + y), QPointF(x - half + 14 + 20 * k, self.TOP + y))
                frame = QRectF(x - 45, self.TOP, 90, 66)
            else:       # a slide in its mount
                p.setPen(QPen(QColor("#9a9a9a"), 1.5))
                p.setBrush(QColor("#ffffff"))
                p.drawPath(rounded(QRectF(x - 52, self.TOP - 12, 104, 90), 6))
                frame = QRectF(x - 40, self.TOP + 4, 80, 58)
            picture = now["row"].get(n)
            if picture:
                put_picture(p, frame, picture)
                put_tick(p, frame.bottomRight() - QPointF(16, 16), 12)
            else:
                here = n == now["slot"]
                p.setPen(QPen(QColor(WARM), 4) if here else QPen(QColor("#8a8a8a"), 1.5))
                p.setBrush(QColor("#ffe3d3" if here else "#ffffff"))
                p.drawPath(rounded(frame, 3))
                put_text(p, frame, "–" if n in now["row"] else str(n), 34, "#1a1a1a" if here else "#767676")

    def _cassette(self, p, now):
        p.save()
        p.translate(self.MIDDLE + now["x"], 0)
        self._tray(p)
        p.translate(0, now["lift"])
        p.setOpacity(now["seen"])
        self._pictures(p, now)
        p.restore()

    def paintEvent(self, event):
        t = self.now() % self.SECONDS[self.kind]
        now = self.pose(t)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        scale = min(self.width() / self.WIDTH, self.height() / self.HEIGHT)
        p.translate((self.width() - self.WIDTH * scale) / 2, (self.height() - self.HEIGHT * scale) / 2)
        p.scale(scale, scale)
        p.setClipRect(QRectF(0, 0, self.WIDTH, self.HEIGHT))
        c = self.MIDDLE
        window = QRectF(c - 54, self.TOP - 18, 108, 102)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#dcdcd8"))
        p.drawPath(rounded(QRectF(c - 135, 318, 270, 12), 6))
        self._cassette(p, now)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2a2a"))
        p.drawPath(rounded(QRectF(c - 95, 52, 190, 270), 20))
        p.setBrush(QColor("#111111"))
        p.drawPath(rounded(window, 8))
        p.save()
        p.setClipPath(rounded(window, 8), Qt.IntersectClip)
        self._cassette(p, now)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(LIT), 7) if now["click"] else QPen(QColor("#8a8a8a"), 3))
        p.drawPath(rounded(window, 8))
        p.setPen(Qt.NoPen)
        for x, size, colour in ((-40, 9, "#555555"), (0, 9, "#555555"), (40, 5, LIT)):
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(c + x, 285), size, size)
        if now["push"]:
            way = now["push"]
            p.save()
            p.translate(c + 330 + way * 8 * math.sin(t * 7), 78)
            p.scale(way, 1)
            p.setOpacity(.72 + .28 * math.sin(t * 7))
            p.setPen(QPen(QColor(WARM), 15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(-60, 0), QPointF(50, 0), QPointF(20, -28), QPointF(50, 0), QPointF(20, 28)])
            p.restore()
        if now["click"]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GREEN))
            p.drawPath(rounded(QRectF(c - 64, 2, 128, 42), 21))
            p.setPen(QPen(Qt.white, 4.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline([QPointF(c - 44, 23), QPointF(c - 37, 30), QPointF(c - 24, 16)])
            put_text(p, QRectF(c - 20, 2, 76, 42), "Klikk", 24, "#ffffff")
        put_text(p, QRectF(c - 420, 346, 840, 44), now["text"], min(29, 22 / scale), bold=False)
        p.end()


class ScanPicture(Moving):
    """A photo with a bar moving over it, while a scan is running."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(270, 180)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(3.6, 3.6)
        p.setPen(QPen(QColor("#1a1a1a"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(rounded(QRectF(7, 3, 60, 44), 3))
        p.drawEllipse(QPointF(22, 15), 4, 4)
        p.drawPolyline([QPointF(x, y) for x, y in ((7, 39), (22, 26), (31, 33), (47, 18), (67, 38))])
        y = 6 + 38 * ease(1 - abs(1 - self.now() % 4 / 2))
        p.setPen(QPen(QColor(WARM), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(3, y), QPointF(71, y))
        p.end()


class StepPage(QWidget):
    """One thing to do: a title, maybe a drawing, a green button, and quieter buttons around it."""

    def __init__(self, act, drawing=None):
        super().__init__()
        self.act = act          # runs what a button does
        self.drawing = drawing
        self.does = {}
        self.title = QLabel(objectName="step", alignment=Qt.AlignCenter, wordWrap=True)
        self.text = QLabel(objectName="message", alignment=Qt.AlignCenter, wordWrap=True)
        self.go = GoButton()
        self.go.clicked.connect(lambda: self.press("go"))
        self.other = button("", lambda: self.press("other"), style="wide", height=66)
        self.left = button(" ", lambda: self.press("left"), "back")
        self.right = button("", lambda: self.press("right"))
        for b in (self.go, self.other):
            b.setFixedWidth(600)
        foot = QHBoxLayout()
        foot.addWidget(self.left)
        foot.addStretch()
        foot.addWidget(self.right)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        if not drawing:
            layout.addStretch(1)
        layout.addWidget(self.title)
        layout.addWidget(self.text)
        if drawing:
            layout.addWidget(drawing, 1)
        layout.addWidget(self.go, alignment=Qt.AlignHCenter)
        layout.addWidget(self.other, alignment=Qt.AlignHCenter)
        if not drawing:
            layout.addStretch(1)
        layout.addLayout(foot)

    def press(self, name):
        self.act(self.does[name])

    def fill(self, title, text="", go=None, scan=True, other=None, left=None, right=None, icon="back"):
        """go, other, left and right are (text, what it does), or None to hide the button. icon is for left."""
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.does = {}
        for name, what in (("go", go), ("other", other), ("left", left), ("right", right)):
            b = getattr(self, name)
            b.setVisible(what is not None)
            if what:
                self.does[name] = what[1]
                b.setText(("  " if name == "left" else "") + what[0])
        self.go.show_scan(scan)
        self.left.setIcon(QIcon(f"icons:{icon}.png"))
