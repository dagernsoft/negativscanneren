# SPDX-License-Identifier: GPL-3.0-or-later
"""The look of the app, its buttons, and the preview that can be zoomed."""
from pathlib import Path

import cv2
from PySide6.QtCore import QDir, QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton, QWidget

import imaging

QDir.addSearchPath("icons", str(Path(__file__).resolve().parent / "icons"))

STYLE = """
QWidget { background: #fafafa; color: #1a1a1a; font-size: 20px; }
QLabel#title { font-size: 38px; font-weight: 600; }
QLabel#message { font-size: 23px; }
QLabel#small { color: #5a5a5a; font-size: 18px; }
QLabel#error { color: #a02617; }
QPushButton, QToolButton { background: #ffffff; border: 1px solid #b5b5b5; border-radius: 10px; padding: 8px 14px; }
QPushButton:hover, QToolButton:hover { background: #f0f0f0; border-color: #1a1a1a; }
QPushButton:focus, QToolButton:focus { border: 2px solid #1a1a1a; }
QPushButton:pressed, QToolButton:pressed { background: #e2e2e2; }
QPushButton:disabled, QToolButton:disabled { color: #a3a3a3; border-color: #dedede; background: #fafafa; }
QToolButton { font-size: 27px; font-weight: 600; border-radius: 16px; padding: 18px; }
QPushButton#small { font-size: 19px; padding: 6px 14px; }
QPushButton#version { background: transparent; border: 1px solid #d4d4d4; color: #5a5a5a; font-size: 16px;
                      padding: 3px 10px; }
QPushButton#version:hover { border-color: #1a1a1a; }
QPushButton#small:checked { background: #e4e4e4; border-color: #1a1a1a; }
QPushButton#go, QPushButton#next { background: #1f7a3f; color: #ffffff; border: 2px solid #1f7a3f; border-radius: 14px;
                                    font-size: 27px; font-weight: 600; }
QPushButton#go:hover, QPushButton#next:hover { background: #196634; }
QPushButton#go:focus, QPushButton#next:focus { border-color: #1a1a1a; }
QPushButton#go:disabled, QPushButton#next:disabled { background: #b8b8b8; border-color: #b8b8b8; color: #fafafa; }
QPushButton#next { font-size: 25px; }
QPushButton#wide { font-size: 22px; border-radius: 12px; }
QLabel#step { font-size: 36px; font-weight: 600; }
QLabel#ask { font-size: 29px; font-weight: 600; }
QPushButton#same { background: #ffffff; border: 3px solid #1f7a3f; border-radius: 12px; font-size: 22px; font-weight: 600; }
QPushButton#same:hover { background: #eef6f0; }
QWidget#strip, QLabel#strip { background: #fff3ec; border-radius: 10px; font-size: 18px; }
QPlainTextEdit { background: #ffffff; border: 1px solid #8a8a8a; border-radius: 8px; padding: 4px; }
QPlainTextEdit:focus { border: 2px solid #1a1a1a; }
QPushButton#choice, QPushButton#recent { padding: 6px 8px; }
QPushButton#choice:checked { background: #1a1a1a; border-color: #1a1a1a; color: #ffffff; }
QPushButton#recent { background: #ededed; border-color: #cfcfcf; font-size: 18px; }
QLineEdit, QComboBox { background: #ffffff; border: 1px solid #8a8a8a; border-radius: 8px; padding: 4px 10px; }
QLineEdit:focus, QComboBox:focus { border: 2px solid #1a1a1a; }
QComboBox::drop-down { border: none; width: 34px; }
QComboBox::down-arrow { image: url(icons:down.png); width: 20px; height: 20px; }
QListWidget { background: #ffffff; border: 1px solid #cfcfcf; border-radius: 10px; font-size: 15px; }
QListWidget::item:selected { background: #dcdcdc; color: #1a1a1a; border-radius: 6px; }
QToolButton#book { font-size: 20px; border-radius: 10px; padding: 12px; }
QPushButton#tab { padding: 6px 20px; }
QPushButton#tab:checked { background: #1a1a1a; border-color: #1a1a1a; color: #ffffff; }
QFrame#notice, QFrame#notice QLabel { background: #1a1a1a; color: #ffffff; font-size: 19px; }
QFrame#notice { border-radius: 12px; }
QFrame#notice QPushButton { color: #1a1a1a; padding: 4px 16px; }
QFrame#bubble { background: #ffffff; border: 3px solid #ff7a3d; border-radius: 16px; }
QFrame#bubble QLabel { background: #ffffff; }
QFrame#bubble QLabel#message { font-size: 21px; }
QFrame#bubble QLabel#ask { font-size: 26px; }
QFrame#bubble QLabel#badge { background: #ff7a3d; color: #1a1a1a; border-radius: 8px; padding: 3px 12px; font-weight: 600; }
QFrame#bubble QPushButton#next { padding: 4px 18px; font-size: 22px; }
QScrollArea { border: none; }
QCheckBox { spacing: 12px; padding: 5px; }
QCheckBox::indicator { width: 28px; height: 28px; border: 1px solid #6a6a6a; border-radius: 7px; background: #ffffff; }
QCheckBox::indicator:checked { background: #1a1a1a; border-color: #1a1a1a; image: url(icons:done-white.png); }
QCheckBox:focus { text-decoration: underline; }
QProgressBar { border: 1px solid #b5b5b5; border-radius: 8px; min-height: 28px; max-height: 28px;
               text-align: center; background: #ffffff; font-size: 17px; }
QProgressBar::chunk { background: #ffb48f; border-radius: 7px; }
"""


def button(text, action, icon=None, style="", height=50):
    b = QPushButton(f"  {text}" if icon else text, objectName=style)
    b.setMinimumHeight(height)
    if icon:
        b.setIcon(QIcon(f"icons:{icon}.png"))
        b.setIconSize(QSize(24, 24))
    b.clicked.connect(lambda: action())
    return b


LIGHT, WARM, GREEN = "#ffffff", "#ff7a3d", "#1f7a3f"


def ink(colour, alpha, width):
    c = QColor(colour)
    c.setAlphaF(alpha)
    return QPen(c, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


class GoButton(QPushButton):
    """The green button, which is always the way forward.

    When it starts a scan, it shows a small photo, and a bar moves slowly over it every few seconds.
    """
    SWEEP, REST = 3.0, 3.0      # seconds
    WIDTH, HEIGHT = 58, 42      # the photo

    def __init__(self, text="", scan=False):
        super().__init__(text, objectName="go")
        self.at = None          # fixed time, for tests
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self.tick)
        self.setMinimumHeight(84)
        self.show_scan(scan)

    def show_scan(self, scan):
        self.scan = scan
        self.setStyleSheet(f"padding-left: {self.WIDTH + 32}px;" if scan else "")
        self.setIcon(QIcon() if scan else QIcon("icons:done-white.png"))
        self.setIconSize(QSize(46, 30))       # wider than the tick, to keep it away from the text
        self.clock.start()

    def showEvent(self, event):
        self.clock.start()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()

    def photo(self):
        middle = (self.width() + self.WIDTH + 16) / 2
        left = middle - self.fontMetrics().horizontalAdvance(self.text()) / 2 - self.WIDTH - 20
        return QRectF(max(12, left), (self.height() - self.HEIGHT) / 2, self.WIDTH, self.HEIGHT)

    def tick(self):
        if self.scan and self.clock.elapsed() / 1000 % (self.SWEEP + self.REST) < self.SWEEP + 0.2:
            self.update(self.photo().adjusted(-10, -8, 10, 8).toRect())

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.scan:
            return
        now = self.at if self.at is not None else self.clock.elapsed() / 1000
        part = now % (self.SWEEP + self.REST) / self.SWEEP
        f = self.photo()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        at = lambda a, b: QPointF(f.left() + f.width() * a, f.top() + f.height() * b)
        p.setPen(ink(LIGHT, 1.0, 2.4))
        p.drawPolyline([at(*c) for c in ((0, .82), (.24, .52), (.38, .68), (.64, .34), (1, .76))])
        p.drawEllipse(at(.24, .25), f.height() * .09, f.height() * .09)
        p.drawRoundedRect(f, 4, 4)
        if part < 1:
            y = f.top() + part * part * (3 - 2 * part) * f.height()
            seen = min(1.0, 8 * part, 8 * (1 - part))      # fades in and out at the ends
            glow = min(f.height() * 0.45, y - f.top())
            g = QLinearGradient(0, y - glow, 0, y)
            a, b = QColor(WARM), QColor(WARM)
            a.setAlphaF(0)
            b.setAlphaF(0.55 * seen)
            g.setColorAt(0, a)
            g.setColorAt(1, b)
            p.fillRect(QRectF(f.left() + 1, y - glow, f.width() - 2, glow), g)
            p.setPen(ink(WARM, seen, 3.5))
            p.drawLine(QPointF(f.left() - 6, y), QPointF(f.right() + 6, y))
        p.end()


class Preview(QWidget):
    """Shows a picture. The wheel or the touchpad zooms, dragging moves, a double-click fits it again."""
    zoomed = Signal(bool)
    CLOSEST = 3.0       # screen pixels for each pixel in the picture

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 300)
        self.text = ""
        self.drag = None
        self.clear("")

    def clear(self, text):
        """Show a text instead of a picture."""
        self.text = text
        self.levels = []        # the picture at full, half and quarter size, before changes
        self.source = None
        self.fit()

    def show_picture(self, picture, light, turns, mirror, at=(0, 0), keep=False):
        """Show a picture with the changes that have been chosen.

        at is where it lies inside the original, as (y, x). With keep, a zoomed view stays
        on the same spot, also when switching between the original and the finished picture.
        """
        spot = self.spot() if keep and self.levels and self.zoom > 1 else None
        if picture is not self.source:
            self.source = picture
            self.levels = [picture]
            for _ in range(2):
                h, w, _ = self.levels[-1].shape
                self.levels.append(cv2.resize(self.levels[-1], (w // 2, h // 2), interpolation=cv2.INTER_AREA))
        self.changes, self.at = (light, turns, mirror), at
        self.images = {}        # made when they are needed
        h, w, _ = picture.shape
        self.size_ = (h, w) if turns % 2 else (w, h)
        if spot is None:
            self.fit()
        else:
            (x, y), scale = spot
            self.zoom = max(1.0, scale / self.fit_scale())
            self.middle = QPointF((x - at[1]) / self.size_[0], (y - at[0]) / self.size_[1])
            self.settle()

    def fit(self):
        self.zoom, self.middle = 1.0, QPointF(0.5, 0.5)
        self.settle()

    # ---- where things are ----
    def fit_scale(self):
        """Screen pixels for each picture pixel when the whole picture is showing."""
        w, h = self.size_
        return min((self.width() - 20) / w, (self.height() - 20) / h)

    def scale(self):
        return self.fit_scale() * self.zoom

    def spot(self):
        """The middle of the view, counted in pixels of the original, and the scale."""
        w, h = self.size_
        return (self.middle.x() * w + self.at[1], self.middle.y() * h + self.at[0]), self.scale()

    def place(self):
        """Where the whole picture lies on the screen. Some of it may be outside."""
        w, h = (n * self.scale() for n in self.size_)
        return QRectF(self.width() / 2 - self.middle.x() * w, self.height() / 2 - self.middle.y() * h, w, h)

    def settle(self):
        """Keep the picture inside the view, and draw it."""
        if self.levels:
            half = [min(0.5, side / (2 * n * self.scale())) for side, n in
                    zip((self.width(), self.height()), self.size_)]
            self.middle = QPointF(*(min(1 - m, max(m, v)) for m, v in zip(half, (self.middle.x(), self.middle.y()))))
        bigger = bool(self.levels) and self.zoom > 1
        self.setCursor(Qt.OpenHandCursor if bigger else Qt.ArrowCursor)
        self.zoomed.emit(bigger)
        self.update()

    # ---- mouse and touchpad ----
    def wheelEvent(self, event):
        # Two fingers on a touchpad, and pinching, also arrive here in Windows.
        steps = event.angleDelta().y() / 120
        if not self.levels or not steps:
            return
        old = self.place()
        spot = event.position()
        x, y = (spot.x() - old.x()) / old.width(), (spot.y() - old.y()) / old.height()
        most = max(1.0, self.CLOSEST / self.fit_scale())
        self.zoom = min(most, max(1.0, self.zoom * 1.25 ** steps))
        if self.zoom < 1.02:
            self.zoom = 1.0
        w, h = (n * self.scale() for n in self.size_)     # keep the spot under the pointer
        self.middle = QPointF(x + (self.width() / 2 - spot.x()) / w, y + (self.height() / 2 - spot.y()) / h)
        self.settle()
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.levels and self.zoom > 1:
            self.drag = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            move, self.drag = event.position() - self.drag, event.position()
            whole = self.place()
            self.middle -= QPointF(move.x() / whole.width(), move.y() / whole.height())
            self.settle()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.settle()

    def mouseDoubleClickEvent(self, event):
        self.fit()

    def resizeEvent(self, event):
        self.settle()

    # ---- drawing ----
    def image(self):
        """The smallest copy that is still sharp enough on this screen."""
        needed = self.scale() * self.devicePixelRatioF()
        level = 2 if needed <= 0.25 else 1 if needed <= 0.5 else 0
        if level not in self.images:
            data = imaging.adjust(self.levels[level], *self.changes)
            h, w, _ = data.shape
            self.images[level] = QImage(data.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        return self.images[level]

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.fillPath(frame, QColor("#1f1f1f"))
        if self.levels:
            p.setClipPath(frame)
            image, place = self.image(), self.place()
            seen = place.intersected(QRectF(self.rect()))
            a, b = image.width() / place.width(), image.height() / place.height()
            p.drawImage(seen, image, QRectF((seen.x() - place.x()) * a, (seen.y() - place.y()) * b,
                                            seen.width() * a, seen.height() * b))
        else:
            p.setPen(QColor("#d8d8d8"))
            p.drawText(self.rect(), Qt.AlignCenter, self.text)
        p.end()
