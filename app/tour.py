# SPDX-License-Identifier: GPL-3.0-or-later
"""Hjelp: points at one thing at a time on the screen that is showing, and tells what it is for.

The button «Hjelp» goes through everything on the screen. It also starts by itself: with everything
the first time a screen is used, and with only what is new there after an update.

To tell about something new, give its line in SCREENS the version it came in. If it is an old thing
that works in a new way, add what to say about it as news.
"""
import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import updates
from widgets import WARM, button

log = logging.getLogger("negativscanneren")
BEFORE = "2.5"      # those who used the app before it had this, are told what came after this version


@dataclass
class Step:
    find: Callable      # gets the window, and gives a widget, several, (widget, part of it), or None
    title: str
    text: str
    since: str = "0"    # the version it came in
    news: str = ""      # said instead of text when it is new
    only: str = ""      # "first" or "news": left out the other times


def first_picture(w):
    view = w.find_page.pictures
    return (view.viewport(), view.visualItemRect(view.item(0))) if view.count() else None


SCREENS = {
    "start": [
        Step(lambda w: None, "Velkommen!", "Jeg viser deg hva du kan gjøre her, én ting om gangen.\n"
             "Trykk «Neste» når du har lest.", only="first"),
        Step(lambda w: None, "Programmet er oppdatert", "Jeg viser deg hva som er nytt, én ting om gangen.\n"
             "Trykk «Neste» når du har lest.", only="news", since="2.8"),
        Step(lambda w: w.kind_buttons, "Her starter du", "Velg «Negativer» eller «Lysbilder», etter hva du skal skanne."),
        Step(lambda w: w.clean, "Fjern støv og riper", "Gir penere bilder, men hvert bilde tar lengre tid. "
             "La den være på til vanlig."),
        Step(lambda w: w.large, "Ekstra store bilder", "For bilder som skal trykkes stort. Til vanlig trenger du den ikke."),
        Step(lambda w: w.find_button, "Finn bilder", "Her ser du alle bildene du har skannet. Du kan søke i dem, "
             "slette dem og lage bøker av dem.", "2.7",
             "Inne i «Finn bilder» kan du nå se bildene store, slette dem og lage bøker av dem."),
        Step(lambda w: w.version_button, "Versjon", "Virker en ny versjon dårlig, kan du gå tilbake til den forrige her."),
        Step(lambda w: w.start_help, "Hjelp", "Lurer du på noe, trykker du her. Da viser jeg deg rundt igjen. "
             "Knappen finnes på de fleste skjermene.", "2.8"),
    ],
    "insert": [
        Step(lambda w: w.cassette, "Slik gjør du det", "Tegningen viser hvordan kassetten skal inn i skanneren."),
        Step(lambda w: w.move_page.go, "Den grønne knappen", "Når kassetten er på plass, starter du skanningen her. "
             "Grønn knapp er alltid veien videre."),
        Step(lambda w: w.row_bar, "Bildene på raden", "Her ser du hvor langt du er kommet. "
             "Bilder du har beholdt, får en grønn hake."),
        Step(lambda w: w.move_page.left, "Tilbake", "Her kommer du tilbake til forsiden."),
    ],
    "move": [
        Step(lambda w: w.cassette, "Flytt kassetten", "Tegningen viser hvordan. Skyv kassetten ett hakk, "
             "til du kjenner et lite klikk."),
        Step(lambda w: w.move_page.go, "Skann neste bilde", "Når kassetten er flyttet, starter du skanningen her."),
        Step(lambda w: w.move_page.left, "Tilbake til forrige bilde", "Her kan du se på bildet en gang til og endre det."),
        Step(lambda w: w.move_page.right, "Er raden kortere?", "Er det ikke flere bilder, trykker du her i stedet."),
        Step(lambda w: w.row_bar, "Bildene på raden", "Grønn hake betyr at bildet er beholdt. "
             "Det oransje er det neste."),
    ],
    "scanning": [
        Step(lambda w: w.bar, "Skanneren jobber", "Her ser du hvor langt den er kommet. La kassetten stå i ro så lenge."),
        Step(lambda w: w.cancel_button, "Avbryt", "Stopper skanningen. Du kan skanne bildet på nytt etterpå."),
    ],
    "keep": [
        Step(lambda w: w.preview, "Her er bildet", "Det er allerede justert og lagret. Rull med musen for å se det nærmere."),
        Step(lambda w: w.yes_button, "Behold", "Er du fornøyd med bildet, går du videre her."),
        Step(lambda w: w.discard_button, "Forkast", "Legger bildet i papirkurven. Du kan angre, eller skanne det på nytt."),
        Step(lambda w: (*w.edit_buttons, w.undo_button), "Endre bildet", "Gjør det lysere eller mørkere, eller snu det. "
             "«Angre» tar bort den siste endringen."),
        Step(lambda w: w.view_button, "Vis originalen", "Viser skanningen slik den var, uten rens og beskjæring."),
        Step(lambda w: w.report_button, "Meld fra om bildet", "Ser bildet rart ut, lager du en rapport her. "
             "Da kan den som hjelper deg, se på det."),
    ],
    "twice": [
        Step(lambda w: w.twice_go, "Ikke flyttet?", "Ble kassetten stående, trykker du her. Da blir ikke bildet lagret to ganger."),
        Step(lambda w: w.twice_new, "Nytt bilde likevel?", "Er det et nytt bilde som bare ligner, trykker du her."),
    ],
    "ask": [
        Step(lambda w: w.ask_page.photo, "Bildet du nettopp beholdt", "Spørsmålene handler om dette bildet. "
             "Svarene gjør det lett å finne igjen.", "2.6"),
        Step(lambda w: w.ask_page.strip, "Skanneren jobber imens", "Ta den tiden du trenger. "
             "Er skanningen ferdig først, venter det nye bildet på deg.", "2.6"),
        Step(lambda w: w.ask_page.buttons, "Svar du har brukt før", "Passer et av dem, er det nok å trykke på det.", "2.11",
             "Se på bildet, og trykk på navnene til alle du ser. Knappen «Samme som forrige» er borte."),
        Step(lambda w: (w.ask_page.typing, w.ask_page.text), "Skriv selv", "Her kan du skrive svaret med egne ord.", "2.6"),
        Step(lambda w: w.ask_page.go, "Videre", "Når du har svart, går du videre her.", "2.6"),
        Step(lambda w: (w.ask_page.nobody, w.ask_page.unknown), "Vet du ikke?", "Det er helt greit. "
             "Trykk her, så kommer neste spørsmål.", "2.6"),
        Step(lambda w: w.ask_page.back, "Tilbake", "Her kan du rette på det forrige svaret.", "2.6"),
    ],
    "together": [
        Step(lambda w: w.ask_page.buttons, "To bilder ved siden av hverandre", "Se på begge. Er de fra samme sted og samme tid, "
             "trykker du «Ja», og slipper å svare på det en gang til. Ellers trykker du «Nei».", "2.11"),
    ],
    "discarded": [
        Step(lambda w: w.talk_page.go, "Skann på nytt", "Prøver det samme bildet en gang til. La kassetten stå."),
        Step(lambda w: w.talk_page.other, "Gå videre", "Hopper over dette bildet."),
        Step(lambda w: w.talk_page.left, "Angre", "Henter bildet tilbake fra papirkurven."),
    ],
    "full": [
        Step(lambda w: w.talk_page.go, "Raden er ferdig", "Er alle bildene på raden skannet, går du videre her."),
        Step(lambda w: w.talk_page.other, "Ett bilde til", "Noen rader er lengre. Da skanner du ett bilde til her."),
        Step(lambda w: w.talk_page.left, "Tilbake", "Her kan du se på det siste bildet en gang til."),
    ],
    "new": [
        Step(lambda w: w.cassette, "Bytt i kassetten", "Tegningen viser hvordan du tar kassetten ut, bytter og setter den inn igjen."),
        Step(lambda w: w.move_page.go, "Fortsett", "Når du har byttet, skanner du videre her."),
        Step(lambda w: w.move_page.other, "Flere enn fire lysbilder?", "Ligger det flere lysbilder i kassetten, trykker du her. "
             "Ellers bruker du den grønne knappen.", "2.10"),
        Step(lambda w: w.move_page.left, "Negativer eller lysbilder", "Her bytter du mellom negativer og lysbilder."),
        Step(lambda w: w.move_page.right, "Ferdig for i dag?", "Da trykker du her. Alt er allerede lagret."),
    ],
    "grid": [
        Step(first_picture, "Se et bilde stort", "Trykk på et bilde for å se det stort. Der kan du også endre det eller slette det.",
             "2.7"),
        Step(lambda w: (w.find_page.text, w.find_page.period), "Søk", "Skriv et navn, et sted eller en tur, eller velg en tid."),
        Step(lambda w: w.find_page.kind, "Hva slags bilde", "Viser bare bilder av én type. Trykk en gang til for å se alle igjen."),
        Step(lambda w: w.find_page.multi_button, "Velg flere", "Her kan du merke eller slette mange bilder på en gang, eller legge dem i en bok.",
             "2.7"),
        Step(lambda w: w.find_page.tabs["Bøker", False], "Bøker", "Her samler du bildene i bøker, med kapitler og historier.",
             "2.7"),
        Step(lambda w: w.find_page.folder_button, "Åpne mappen", "Viser bildene i Windows, for eksempel for å kopiere dem."),
        Step(lambda w: w.find_page.back, "Til forsiden", "Her kommer du tilbake når du vil skanne mer."),
    ],
    "multi": [
        Step(first_picture, "Velg bilder", "Trykk på hvert bilde du vil ha med. De valgte får en grønn hake.", "2.7"),
        Step(lambda w: w.find_page.multi_buttons, "Gjør noe med dem", "Knappene her gjelder alle bildene du har valgt.", "2.7"),
        Step(lambda w: w.find_page.back, "Avbryt", "Går tilbake uten å gjøre noe.", "2.7"),
    ],
    "large": [
        Step(lambda w: w.find_page.view, "Bildet", "Rull med musen for å se det nærmere.", "2.7"),
        Step(lambda w: w.find_page.large_put, "Legg i en bok", "Velg hvilken bok bildet skal med i. "
             "Det kan ligge i flere bøker.", "2.7"),
        Step(lambda w: w.find_page.large_tag, "Endre merking", "Her retter du hvem, hvor og når."),
        Step(lambda w: w.find_page.large_flip, "Speilvend", "Bytter om høyre og venstre, hvis bildet er speilvendt."),
        Step(lambda w: w.find_page.large_delete, "Slett bildet", "Legger bildet i papirkurven. Du kan angre med en gang.", "2.7"),
        Step(lambda w: (w.find_page.newer, w.find_page.older), "Bla i bildene", "Går til forrige eller neste bilde.", "2.7"),
        Step(lambda w: w.find_page.back, "Alle bilder", "Her kommer du tilbake til alle bildene.", "2.7"),
    ],
    "shelf": [
        Step(lambda w: w.find_page.new_card, "Ny bok", "Her lager du en bok og gir den et navn. "
             "Har du merket bilder med en tur, kan du lage boka av den.", "2.7"),
        Step(lambda w: w.find_page.book_cards, "Bøkene dine", "Trykk på en bok for å åpne den.", "2.7"),
        Step(lambda w: w.find_page.tabs["Alle bilder", True], "Alle bilder", "Her kommer du tilbake til bildene.", "2.7"),
    ],
    "one": [
        Step(lambda w: w.find_page.one_view, "Ett bilde om gangen", "Du ser ett og ett bilde, og svarer om det skal med i boka.", "2.7"),
        Step(lambda w: w.find_page.yes, "Ja", "Da legges bildet i boka.", "2.7"),
        Step(lambda w: w.find_page.no, "Nei", "Bildet blir ikke med i boka, men det blir ikke slettet.", "2.7"),
        Step(lambda w: w.find_page.previous, "Forrige bilde", "Her kan du gå tilbake og ombestemme deg.", "2.7"),
        Step(lambda w: w.find_page.back, "Ta en pause", "Du kan stoppe når du vil. Svarene dine blir husket.", "2.7"),
    ],
    "inside": [
        Step(lambda w: w.find_page.inside.view, "Det som er i boka", "Her er bildene i rekkefølge. Trykk på et bilde for å velge det, "
             "eller dra det dit du vil.", "2.7"),
        Step(lambda w: (w.find_page.inside.earlier, w.find_page.inside.later), "Flytt", "Flytter det du har valgt, "
             "fram eller bak i boka.", "2.7"),
        Step(lambda w: w.find_page.inside.out, "Ta ut av boka", "Bildet forsvinner fra boka, men det blir ikke slettet.", "2.7"),
        Step(lambda w: (w.find_page.inside.story, w.find_page.inside.chapter), "Historier og kapitler",
             "Skriv noe som skal stå mellom bildene, eller del boka i kapitler.", "2.7"),
        Step(lambda w: (w.find_page.inside.rename, w.find_page.inside.delete), "Selve boka", "Gi boka et nytt navn, eller slett den. "
             "Bildene blir aldri slettet.", "2.7"),
        Step(lambda w: w.find_page.inside.add, "Legg til bilder", "Her finner du flere bilder til boka.", "2.7"),
        Step(lambda w: w.find_page.inside.done, "Ferdig sortert", "Trykk her når boka er slik du vil ha den. "
             "Du kan sortere videre senere.", "2.7"),
    ],
    "tags": [
        Step(lambda w: w.tag_page.pictures, "Bildene du merker", "Det du skriver, gjelder alle bildene som er valgt her."),
        Step(lambda w: w.tag_page.steps, "Hva du vet om dem", "Fyll ut det du vet. Resten kan stå tomt."),
        Step(lambda w: (w.tag_page.back, w.tag_page.next), "Videre", "Det er tre sider. Endringene lagres når du er ferdig."),
    ],
}
QUIET = {"scanning", "twice"}       # only when he asks: the screen changes soon, or explains itself


class Seen:
    """Remembers which screens have been shown, and in which version."""

    def __init__(self, file, experienced):
        self.file = file
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            self.before = str(data["before"])
            self.screens = {str(k): str(v) for k, v in data["screens"].items()}
            for v in (self.before, *self.screens.values()):
                updates.number(v)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            if not isinstance(e, FileNotFoundError):
                log.warning("Help: cannot read what has been shown: %s", e)
            self.before, self.screens = BEFORE if experienced else "0", {}

    def steps(self, screen):
        """(the steps he has not seen on this screen, "first" or "news")"""
        last = self.screens.get(screen, self.before)
        new = [s for s in SCREENS.get(screen, ()) if last == "0" or updates.number(s.since) > updates.number(last)]
        return new, "first" if last == "0" else "news"

    def done(self, screen):
        self.screens[screen] = updates.VERSION
        try:
            part = self.file.with_name(self.file.name + ".part")
            part.write_text(json.dumps({"before": self.before, "screens": self.screens}), encoding="utf-8")
            os.replace(part, self.file)
        except OSError:
            log.exception("Help: cannot remember what has been shown")


class Tour(QWidget):
    """Lies over the whole window while it shows something, so that nothing below can be pressed."""
    PAUSE = 0.35        # seconds before a new bubble takes clicks
    WIDTH = 480
    GAP = 58            # room for the arrow
    EDGE = 12

    def __init__(self, window, seen):
        super().__init__(window)
        self.window_, self.seen = window, seen
        self.screen_, self.mode = "", ""
        self.steps, self.at = [], 0
        self.spot = None            # what it points at
        self.arrow = None           # from, to
        self.changed_at = 0.0
        self.focus_before = None
        self.setFocusPolicy(Qt.StrongFocus)

        self.bubble = QFrame(self, objectName="bubble")
        self.bubble.setFixedWidth(self.WIDTH)
        self.badge = QLabel("Nytt", objectName="badge")
        self.title = QLabel(objectName="ask", wordWrap=True)
        self.text = QLabel(wordWrap=True, textFormat=Qt.PlainText, objectName="message")
        self.number = QLabel(objectName="small")
        self.skip = button("Hopp over", self.press(self.finish), None, "small", 46)
        self.back = button("Forrige", self.press(lambda: self.show_step(self.at - 1)), None, "small", 46)
        self.next = button("Neste", self.press(self.go_on), None, "next", 54)
        self.next.setMinimumWidth(130)
        for b in (self.skip, self.back, self.next):
            b.setFocusPolicy(Qt.NoFocus)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.title, 1)
        top.addWidget(self.badge, 0, Qt.AlignTop)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.skip)
        foot.addStretch()
        foot.addWidget(self.number)
        foot.addStretch()
        foot.addWidget(self.back)
        foot.addWidget(self.next)
        layout = QVBoxLayout(self.bubble)
        layout.setContentsMargins(20, 16, 16, 14)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addSpacing(4)
        layout.addLayout(foot)

        self.timer = QTimer(self, interval=300)     # the things below may move, when a scan is finished
        self.timer.timeout.connect(self.follow)
        window.installEventFilter(self)
        self.hide()

    def press(self, action):
        def run():
            if self.running() and time.monotonic() - self.changed_at >= self.PAUSE:
                action()
        return run

    def running(self):
        return bool(self.steps)

    # ---- starting and stopping ----
    def start(self, screen, by_itself=False):
        """Go through a screen. by_itself: only what he has not seen there. True if there was something."""
        if by_itself:
            steps, mode = self.seen.steps(screen) if screen not in QUIET else ([], "")
        else:
            steps, mode = SCREENS.get(screen, ()), "help"
        self.mode, self.screen_ = mode, screen
        self.steps = [s for s in steps if (not s.only or s.only == mode) and (s.only or self.place_of(s))]
        if not any(not s.only for s in self.steps):
            self.steps = []
            return False
        self.focus_before = self.window_.focusWidget()
        self.setGeometry(self.window_.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.timer.start()
        self.show_step(0)
        return True

    def go_on(self):
        self.show_step(self.at + 1) if self.at < len(self.steps) - 1 else self.finish()

    def finish(self):
        """He has seen it, or does not want to."""
        self.seen.done(self.screen_)
        self.steps = []
        self.bubble.hide()
        self.timer.stop()
        self.update()
        # Stay for a moment without showing, so that a double-click does not press what is below.
        QTimer.singleShot(400, self.leave)

    def leave(self):
        if not self.running():
            self.hide()
            try:
                if self.focus_before and self.focus_before.isVisible() and not self.window_.focusWidget():
                    self.focus_before.setFocus()
            except RuntimeError:    # that button does not exist any longer
                pass
            self.focus_before = None

    def stop(self):
        """Another screen came up. It is not counted as seen."""
        self.steps = []
        self.timer.stop()
        self.hide()

    # ---- one thing at a time ----
    def place_of(self, step):
        """Where the thing is in the window, or None if it is not showing."""
        found = step.find(self.window_)
        if found is None:
            return None
        if isinstance(found, tuple) and len(found) == 2 and isinstance(found[1], QRect):
            places = [found]
        else:
            things = [found] if isinstance(found, QWidget) else found
            places = [(w, w.rect()) for w in things]
        whole = QRect()
        for w, part in places:
            if w.isVisible():
                whole = whole.united(QRect(w.mapTo(self.window_, part.topLeft()), part.size()))
        whole = whole.intersected(self.window_.rect())
        return None if whole.isEmpty() else whole

    def show_step(self, at):
        step, self.at = self.steps[at], at
        self.changed_at = time.monotonic()
        last = at == len(self.steps) - 1
        self.title.setText(step.title)
        self.text.setText(step.news if step.news and self.mode == "news" else step.text)
        self.badge.setVisible(self.mode == "news" and not step.only)
        self.number.setText(f"{at + 1} av {len(self.steps)}")
        self.number.setVisible(len(self.steps) > 1)
        self.skip.setVisible(not last)
        self.back.setVisible(at > 0)
        self.next.setText("Ferdig" if last else "Neste")
        self.bubble.show()
        self.settle()

    def follow(self):
        if self.running() and self.spot != self.place_of(self.steps[self.at]):
            self.settle()

    def settle(self):
        """Put the bubble beside the thing, with an arrow to it."""
        self.spot = spot = self.place_of(self.steps[self.at])
        layout = self.bubble.layout()
        layout.invalidate()
        layout.activate()
        w, h = self.WIDTH, max(layout.totalHeightForWidth(self.WIDTH), layout.totalMinimumSize().height())
        self.bubble.setFixedHeight(h)
        most_x, most_y = self.width() - w - self.EDGE, self.height() - h - self.EDGE
        inside = lambda v, most: max(self.EDGE, min(v, most))
        self.arrow = None
        if spot is None:
            x, y = (self.width() - w) // 2, (self.height() - h) // 2
        else:
            c = spot.center()
            x, y = inside(c.x() - w // 2, most_x), inside(c.y() - h // 2, most_y)
            between = lambda v, low, size: max(low + 30, min(v, low + size - 30))
            if spot.bottom() + self.GAP <= most_y:
                y = spot.bottom() + self.GAP
                self.arrow = QPointF(between(c.x(), x, w), y), QPointF(c.x(), spot.bottom() + 8)
            elif spot.top() - self.GAP - h >= self.EDGE:
                y = spot.top() - self.GAP - h
                self.arrow = QPointF(between(c.x(), x, w), y + h), QPointF(c.x(), spot.top() - 8)
            elif spot.left() - self.GAP - w >= self.EDGE:
                x = spot.left() - self.GAP - w
                self.arrow = QPointF(x + w, between(c.y(), y, h)), QPointF(spot.left() - 8, c.y())
            elif spot.right() + self.GAP <= most_x:
                x = spot.right() + self.GAP
                self.arrow = QPointF(x, between(c.y(), y, h)), QPointF(spot.right() + 8, c.y())
            else:       # it is large. Here the bubble hides the least of the drawings and pictures
                x, y = inside(spot.left(), most_x), most_y
        self.bubble.move(x, y)
        self.update()

    def paintEvent(self, event):
        if not self.running():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = QPainterPath()
        dark.addRect(QRectF(self.rect()))
        if self.spot:
            around = QRectF(self.spot.adjusted(-6, -6, 6, 6))
            hole = QPainterPath()
            hole.addRoundedRect(around, 14, 14)
            dark = dark.subtracted(hole)
        p.fillPath(dark, QColor(0, 0, 0, 120))
        if self.spot:
            p.setPen(QPen(QColor(WARM), 4))
            p.drawRoundedRect(around, 14, 14)
        if self.arrow:
            start, end = self.arrow
            way = end - start
            length = max(1.0, (way.x() ** 2 + way.y() ** 2) ** 0.5)
            way /= length
            side = QPointF(-way.y(), way.x())
            p.setPen(QPen(QColor(WARM), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            tip = end - way * 6
            p.drawLine(start, tip)
            p.drawPolyline([tip - way * 17 + side * 16, tip, tip - way * 17 - side * 16])
        p.end()

    # ---- mouse and keys ----
    def eventFilter(self, thing, event):
        if thing is self.window_ and event.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(self.window_.rect())
            if self.running():
                QTimer.singleShot(0, lambda: self.running() and self.settle())
        return False

    def mousePressEvent(self, event):
        """Nothing below can be pressed, so show where to press instead."""
        if self.running():
            self.next.setStyleSheet(f"border: 5px solid {WARM};")
            QTimer.singleShot(500, lambda: self.next.setStyleSheet(""))

    def wheelEvent(self, event):
        event.accept()

    def focusNextPrevChild(self, forward):
        return True     # Tab must not reach the buttons below

    def keyPressEvent(self, event):
        key = event.key()
        if event.isAutoRepeat() or not self.running():
            return
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Right):
            self.press(self.go_on)()
        elif key == Qt.Key_Left and self.at:
            self.press(lambda: self.show_step(self.at - 1))()
        elif key == Qt.Key_Escape:
            self.press(self.finish)()
