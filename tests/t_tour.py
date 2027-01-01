# The help on every screen, and when it starts by itself. SHOTS is a folder for screenshots, W and H the size
import os,sys,time,tempfile,pathlib,json; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import cv2, numpy as np
from PIL import Image
import app as A, imaging, scanning, tags as T, tour, updates
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
W,H=int(os.environ.get("W",1240)),int(os.environ.get("H",700)); out=os.environ.get("SHOTS"); tour.Tour.PAUSE=0
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
made=lambda seed:cv2.resize(np.random.default_rng(seed).integers(20,235,(6,9,3),np.uint8),(900,600),interpolation=cv2.INTER_CUBIC)
def settle(t=.02):
    e=time.time()+t
    while time.time()<e: q.processEvents()
def until(f,t=5):
    e=time.time()+t
    while not f(): settle(); assert time.time()<e,"timeout"
def window(base,pictures=0):
    root=base/"Bilder æøå"; data=base/"data"; data.mkdir(parents=True,exist_ok=True)
    for i in range(1,pictures+1):
        f=root/"2026-12-31"/f"Negativ {i:03}.jpg"; f.parent.mkdir(parents=True,exist_ok=True); Image.fromarray(made(i)).save(f)
        T.write(f,T.Tags(people=("Kari",),place="Lisboa",trip="Portugal 1987",kind="Privat reise",decade=1980))
    w=A.Window(root,data/"c.json"); w.PAUSE=w.find_page.PAUSE=0; w.ask_scan.disconnect(); w.resize(W,H); w.show(); settle(); return w
new=lambda:pathlib.Path(tempfile.mkdtemp())
def finish(w,p): w.worker.progress.emit(100); w.worker.finished.emit(imaging.Result(p,np.pad(p,((20,20),(30,30),(0,0)),constant_values=250),(20,30)),1800); q.processEvents()
seen_screens=set()
def through(w,name,mode,titles=None):
    """Press Neste to the end, and check every bubble."""
    t=w.tour; assert t.running() and (t.screen_,t.mode)==(name,mode),(name,mode,t.screen_,t.mode,t.running()); seen_screens.add(name); got=[]
    while t.running():
        settle(.03); b=t.bubble.geometry(); got.append(t.title.text()); n=f"{mode}_{name}_{t.at+1}"
        assert t.rect().contains(b) and t.size()==w.size()==w.size() and (w.width(),w.height())==(W,H),(n,b,w.size())
        if t.spot and t.arrow: assert not b.intersects(t.spot),("covers it",n)
        elif t.spot: assert t.spot.width()>500 and t.spot.height()>250,("no arrow",n,t.spot)
        for l in t.bubble.findChildren(QLabel)+t.bubble.findChildren(QPushButton):
            if l.isVisible():
                need=l.heightForWidth(l.width()) if l.hasHeightForWidth() else l.fontMetrics().height()
                assert l.height()>=need and (l.hasHeightForWidth() or l.width()>=l.fontMetrics().horizontalAdvance(l.text())+(30 if isinstance(l,QPushButton) else 0)),("cut",n,l.text())
        if out: w.grab().save(f"{out}/h_{n}.png")
        QTest.mouseClick(t.next,Qt.LeftButton)
    if titles is not None: assert got==titles,got
    until(lambda:not t.isVisible()); return got
def auto(w,name,mode,titles=None): until(lambda:w.tour.running()); return through(w,name,mode,titles)
def skip():
    """Knows nothing. The questions with two pictures are explained the first time."""
    page=k.photo.pixmap
    while w.asking and k.photo.pixmap is page:
        if k.key=="together":
            if "together" not in seen_screens: auto(w,"together","first")
            k.buttons[1].click()
        else: k.unknown.click()
        q.processEvents()
def quiet(w): settle(.25); assert not w.tour.running(),(w.tour.screen_,w.tour.mode)
def help_(w): b=next(b for b in w.findChildren(QPushButton) if b.isVisible() and b.text().strip()=="Hjelp"); QTest.mouseClick(b,Qt.LeftButton); q.processEvents()

# ---- a new user: everything, once for each screen ----
base=new(); w=window(base); k=w.ask_page; f=w.find_page
until(lambda:w.tour.running() and w.kind_buttons[0].isEnabled()); t=w.tour; assert t.title.text()=="Velkommen!" and t.mode=="first"
# nothing below can be pressed, by mouse or by key
p=w.kind_buttons[0].mapTo(w,w.kind_buttons[0].rect().center()); target=w.childAt(p); assert target is t or t.isAncestorOf(target)
QTest.mouseClick(t,Qt.LeftButton,pos=QPoint(20,20)); assert w.pages.currentIndex()==0 and t.at==0
QTest.keyClick(t,Qt.Key_Tab); assert w.focusWidget() is t; QTest.keyClick(t,Qt.Key_Space); assert t.at==1; QTest.keyClick(t,Qt.Key_Left); assert t.at==0
tour.Tour.PAUSE=10; QTest.mouseClick(t.next,Qt.LeftButton); assert t.at==0; tour.Tour.PAUSE=0
w.resize(W-60,H-20); settle(.1); assert t.size()==w.size(); w.resize(W,H); settle(.1)
got=through(w,"start","first"); assert len(got)==7 and "Programmet er oppdatert" not in got,got
assert json.loads((base/"data/hjelp.json").read_text())["screens"]=={"start":updates.VERSION}
w.show_start(); quiet(w); help_(w); assert t.mode=="help" and t.title.text()=="Her starter du"; QTest.keyClick(t,Qt.Key_Escape); assert not t.running() and t.isVisible(); until(lambda:not t.isVisible())
w.kind_buttons[0].click(); auto(w,"insert","first"); w.move_page.go.click(); quiet(w); help_(w); assert t.screen_=="scanning"
# the scan is finished while the help shows: it makes way, and the next one comes
finish(w,made(1)); assert not t.running(); auto(w,"keep","first"); w.edit_buttons[0].click(); help_(w); through(w,"keep","help")
w.yes_button.click(); auto(w,"move","first"); w.move_page.go.click(); auto(w,"ask","first")
# the questions wait, also when the scan is finished below the help
help_(w); assert t.screen_=="ask"; finish(w,made(2)); settle(.4); assert t.running() and w.asking; got=through(w,"ask","help"); assert "Skanneren jobber imens" in got
k.nobody.click(); quiet(w); help_(w); through(w,"ask","help"); skip(); quiet(w); assert w.sides.currentWidget() is w.keep_side
w.discard_button.click(); auto(w,"discarded","first"); w.talk_page.other.click(); quiet(w); w.move_page.go.click(); quiet(w); help_(w); through(w,"scanning","help"); finish(w,made(1)); quiet(w); help_(w); through(w,"twice","help")
w.twice_new.click(); w.yes_button.click(); w.move_page.go.click(); quiet(w); finish(w,made(4)); skip(); quiet(w); w.yes_button.click(); auto(w,"full","first")
w.talk_page.go.click(); quiet(w); assert w.asking; skip(); auto(w,"new","first"); w.move_page.right.click(); quiet(w); assert not w.top.isVisible()
w.close()

# ---- one who used it before: only what is new ----
base=new(); w=window(base,12); t=w.tour; f=w.find_page
auto(w,"start","news",["Programmet er oppdatert","Finn bilder","Hjelp"]); w.kind_buttons[0].click(); quiet(w); w.show_find()
auto(w,"grid","news",["Se et bilde stort","Velg flere","Bøker"]); help_(w); assert len(through(w,"grid","help"))==7
f.show_grid(multi=True); auto(w,"multi","news"); f.pictures.item(0).setSelected(True); settle(.1); w.grab().save(f"{out}/h_multi.png") if out else None
f.show_large(f.found[0]); auto(w,"large","news"); f.step(1); quiet(w); w.change_tags([f.current]); quiet(w); help_(w); through(w,"tags","help"); w.back_to_find(); quiet(w)
f.show_shelf(); auto(w,"shelf","news"); f.show_new([]); quiet(w); assert not f.help_button.isVisible(); f.make_book("Portugal 1987"); auto(w,"one","news"); f.answer(True); f.answer(True); f.show_book(0); auto(w,"inside","news")
f.inside.view.pick(0); quiet(w); help_(w); got=through(w,"inside","help"); assert "Flytt" in got; f.show_shelf(); quiet(w); help_(w); assert "Bøkene dine" in through(w,"shelf","help")
w.close(); w=window(base); quiet(w); w.close()
# 2.10 after 2.8: told about more than four slides only when that button is there
later=new(); (later/"data").mkdir(); (later/"data/hjelp.json").write_text(json.dumps({"before":"2.5","screens":{n:"2.8" for n in tour.SCREENS}})); w=window(later,1); quiet(w)
w.begin(True); w.show_new(); quiet(w); w.begin(False); w.slot=4; w.looks={4:None}; w.show_new(); auto(w,"new","news",["Flere enn fire lysbilder?"]); w.show_new(); quiet(w); w.close()
# 2.11 after 2.8: the new way to answer
later=new(); (later/"data").mkdir(); (later/"data/hjelp.json").write_text(json.dumps({"before":"2.5","screens":{n:"2.8" for n in tour.SCREENS if n!="together"}})); w=window(later,1); k=w.ask_page; w.PAUSE=0
w.begin(True); w.move_page.go.click(); finish(w,made(1)); w.yes_button.click(); w.move_page.go.click(); auto(w,"ask","news",["Svar du har brukt før"]); k.nobody.click(); [k.unknown.click() for _ in range(4)]; quiet(w)
finish(w,made(2)); w.yes_button.click(); w.move_page.go.click(); quiet(w); k.nobody.click(); auto(w,"together","news",["To bilder ved siden av hverandre"]); k.buttons[0].click(); quiet(w); assert k.key=="text"; w.close()
# the next version tells only about itself. Skipping counts as seen, and being interrupted does not
updates.VERSION="99.0"; tour.SCREENS["start"].append(tour.Step(lambda w:w.clean,"Ny ting","Noe nytt.","99.0")); tour.SCREENS["start"][1].since="99.0"
w=window(base); until(lambda:w.tour.running()); assert [s.title for s in w.tour.steps]==["Programmet er oppdatert","Ny ting"]; w.show_find(); quiet(w); w.show_start(); until(lambda:w.tour.running()); QTest.mouseClick(w.tour.skip,Qt.LeftButton); quiet(w); w.show_start(); quiet(w); w.close()
# a file that is damaged, and one that cannot be written
(base/"data/hjelp.json").write_text("{broken"); w=window(base); until(lambda:w.tour.running()); assert w.tour.mode=="news"
def deny(*a): raise PermissionError("no")
real=tour.os.replace; tour.os.replace=deny; w.tour.finish(); tour.os.replace=real; w.show_start(); quiet(w); w.close()
assert seen_screens==set(tour.SCREENS),set(tour.SCREENS)-seen_screens; print("ALL OK")
