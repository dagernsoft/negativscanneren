# Presses through all the steps with made-up pictures. APP is the folder with app.py, SHOTS a folder for screenshots, W and H the size
import os,sys,time,tempfile,pathlib; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import cv2, numpy as np
from PIL import Image
import app as A, imaging, tags as T, scanning
from PySide6.QtWidgets import QApplication,QPushButton,QLabel
A.Seen.steps=lambda *a:([],"")      # the help does not start by itself here
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
base=pathlib.Path(tempfile.mkdtemp()); root=base/"Bilder æøå"; out=os.environ.get("SHOTS")
def made(seed): return cv2.resize(np.random.default_rng(seed).integers(20,235,(6,9,3),np.uint8),(900,600),interpolation=cv2.INTER_CUBIC)
again=lambda p:np.clip(p.astype(int)+np.random.default_rng(99).integers(-6,7,p.shape),0,255).astype(np.uint8)     # the same negative once more
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
w=A.Window(root,base/"c.json"); w.resize(int(os.environ.get("W",1240)),int(os.environ.get("H",700))); w.show(); k=w.ask_page
w.ask_scan.disconnect(); asked=[]; w.ask_scan.connect(lambda *a:asked.append(a))
def finish(p): w.worker.progress.emit(100); w.worker.finished.emit(imaging.Result(p,np.pad(p,((20,20),(30,30),(0,0)),constant_values=250),(20,30)),1800); q.processEvents()
def until(f,t=10):
    e=time.time()+t
    while not f(): q.processEvents(); time.sleep(.005); assert time.time()<e,"timeout"
def shot(n):
    q.processEvents()
    for b in w.steps.currentWidget().findChildren(QPushButton):
        if b.isVisible() and b.text():
            need=max(b.fontMetrics().horizontalAdvance(x) for x in b.text().replace("&&","&").split("\n"))+(0 if b.icon().isNull() else 30)+(90 if getattr(b,"scan",False) else 0)
            assert need<=b.width()-6,("text cut",n,b.text(),need,b.width())
    assert w.width()<=int(os.environ.get("W",1240)) and w.height()<=int(os.environ.get("H",700)),("too large",n,w.size())
    if P() is k:       # nothing on top of anything else
        seen=[x for x in (k.strip,k.title,k.more,k.typing,k.text,k.go,k.error,*k.buttons,k.back) if x.isVisible()]
        for i,a in enumerate(seen):
            for b in seen[i+1:]: assert not a.geometry().intersects(b.geometry()),("overlap",n,a,b)
    if out: w.grab().save(f"{out}/f_{n}.png")
P=lambda:w.steps.currentWidget()
def press(b): assert b.isVisible() and b.isEnabled(),b.text(); w.changed_at=0; b.click(); q.processEvents()
def pick(text): press(next(b for b in k.buttons if b.toolTip()==text))
def skip():
    """Knows nothing about this picture. It does not belong with the one before."""
    page=k.photo.pixmap
    while P() is k and k.photo.pixmap is page: pick("Nei") if k.key=="together" else press(k.unknown)
def type_(text): k.edit.setText(text); press(k.add)
def go(): press((w.move_page if P() is w.move_page else w.talk_page).go)
files=lambda:sorted(x.name for x in root.glob("*/*.jpg"))
G=lambda n:T.read(next(root.glob(f"*/{n}")))
title=lambda:w.talk_page.title.text()
until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); assert P() is w.move_page
w.move_page.go.click(); assert not asked; print("double-click ignored")
# picture 1: nothing to ask about yet
go(); assert P() is w.scanning_page and w.scanning; finish(made(1)); assert P() is w.picture_page and files()==["Negativ 001.jpg"]; shot("keep")
press(w.edit_buttons[0]); press(w.yes_button); assert P() is w.move_page and w.slot==2; shot("move")
press(w.move_page.left); assert P() is w.picture_page and w.slot==1 and not w.saved and not w.pending; press(w.yes_button)
# the questions while picture 2 is scanned
go(); assert P() is k and w.scanning and not k.back.isVisible(); w.worker.progress.emit(40); q.processEvents(); assert k.scan_bar.value()==40; shot("who")
first_picture=k.photo.pixmap.toImage(); press_early=k.unknown; w.changed_at=time.monotonic(); press_early.click(); assert k.key=="people"
assert not k.go.isEnabled(); type_("Kari"); k.edit.setText("Per & Pål, Ola"); press(k.go); assert k.key=="place" and k.answers["people"]==("Kari","Per & Pål","Ola"),k.answers
press(k.back); assert [b.isChecked() for b in k.buttons]==[True]*3; shot("who2"); pick("Ola"); assert k.answers["people"]==("Kari","Per & Pål"); press(k.go)
shot("where"); type_(" Tromsø "); shot("when"); type_("197"); assert k.key=="when" and k.error.isVisible(); shot("when_wrong"); type_("87"); assert k.answers["year"]==1987 and k.answers["decade"]==1980
shot("kind"); pick("Privat reise"); assert k.key=="trip"; shot("trip"); press(k.back); pick("Familie"); assert k.key=="text" and k.answers["trip"]==""; press(k.back); pick("Privat reise"); type_("Nordkapp 1987"); assert k.key=="text"
# the scan is finished first: saved at once, and it waits
finish(made(2)); assert P() is k and not w.scanning and files()==["Negativ 001.jpg","Negativ 002.jpg"] and k.scan_bar.isHidden(); shot("text")
k.text.setPlainText("Vi kjørte oss fast; det regnet,\n og «bilen» stoppet & <røk>.\x07"); press(k.go)
t=G("Negativ 001.jpg"); assert (t.people,t.place,t.year,t.decade,t.kind,t.trip,t.text)==(("Kari","Per & Pål"),"Tromsø",1987,1980,"Privat reise","Nordkapp 1987","Vi kjørte oss fast; det regnet, og «bilen» stoppet & <røk>."),t
assert P() is w.picture_page and w.path.name=="Negativ 002.jpg" and w.sides.currentWidget() is w.keep_side and not w.pending; print("1 tagged while 2 was scanned")
# the same again for picture 2, and the questions are finished first
press(w.edit_buttons[2]); press(w.yes_button); go(); assert k.key=="people" and not any(b.isChecked() for b in k.buttons) and not k.go.isEnabled() and not k.last_photo.isVisible(); shot("who_next"); type_("Ola"); press(k.go)
assert k.key=="together" and k.last_photo.isVisible() and k.last_photo.pixmap is not k.photo.pixmap and k.last_photo.pixmap.toImage()==first_picture and [b.text() for b in k.buttons]==["Ja","Nei"] and k.buttons[0].size()==k.buttons[1].size() and not k.unknown.isVisible() and "Tromsø, 1987, Nordkapp 1987" in k.more.text(); shot("together")
# no, then back, then yes, then back, then no: nothing is left of the yes. The answers from before are ordinary choices
pick("Nei"); assert k.key=="place" and not k.last_photo.isVisible(); shot("no_where"); pick("Tromsø"); assert k.key=="when"; shot("no_when"); press(k.back); press(k.back); assert k.key=="together" and k.buttons[1].isChecked()
pick("Ja"); assert k.key=="text" and k.answers["year"]==1987; press(k.back); assert k.key=="together" and k.buttons[0].isChecked(); pick("Nei"); assert k.key=="place" and k.answers=={"people":("Ola",)},k.answers; press(k.back); pick("Ja"); shot("yes_text")
press(k.unknown); assert P() is w.scanning_page and w.scanning; shot("scanning"); t=G("Negativ 002.jpg"); assert (t.people,t.place,t.year,t.decade,t.kind,t.trip,t.text)==(("Ola",),"Tromsø",1987,1980,"Privat reise","Nordkapp 1987",""),t
im=Image.open(next(root.glob("*/Negativ 002.jpg"))); assert im.height>im.width
# the cassette was not moved
finish(again(made(2))); assert w.sides.currentWidget() is w.twice_side; shot("twice"); press(w.twice_go); assert P() is w.move_page and w.slot==3 and len(files())==2
# discard, undo, and scan again: no questions in between
go(); assert P() is w.scanning_page; finish(made(3)); press(w.discard_button); assert title()=="Bilde 3 er forkastet"; press(w.talk_page.left); assert len(files())==3; press(w.discard_button); go(); assert P() is w.scanning_page; finish(made(3)); press(w.yes_button)
# the scan stops, or is cancelled, during the questions
for how in ("stop","cancel"):
    go(); assert P() is k
    if how=="stop": w.worker.failed.emit(scanning.FAILED)
    else: press(k.scan_stop); assert w.worker.cancel.is_set() and not k.scan_stop.isEnabled(); w.worker.progress.emit(50); q.processEvents(); assert k.scan_text.text()=="Avbryter …"; w.worker.cancelled.emit()
    q.processEvents(); assert P() is k and "ikke skannet" in k.scan_text.text(); shot("q_"+how)
    press(k.nobody); pick("Nei"); press(k.unknown); press(k.unknown); type_("Utsikt"); assert k.key=="text"; press(k.unknown)
    assert P() is w.talk_page and title()==("Skanningen stoppet" if how=="stop" else "Skanningen er avbrutt") and w.slot==(4 if how=="stop" else 5),title()
    go(); assert P() is w.scanning_page; finish(made(4)); 
    if how=="stop": press(w.yes_button); assert w.slot==4 and title().startswith("Alle bildene"); press(w.talk_page.other)
t=G("Negativ 003.jpg"); assert t==T.Tags(kind="Utsikt"),t
# the last picture on the row is asked about at once, also after going back. The answers so far are kept
assert w.sides.currentWidget() is w.twice_side; press(w.twice_new); press(w.yes_button); press(w.move_page.right) if P() is w.move_page else None
if title().startswith("Alle"): press(w.talk_page.go)
assert P() is k and not w.scanning and k.strip.isHidden(); shot("last"); pick("Kari"); press(k.go); press(k.back); press(k.back); assert P() is not k; (press(w.talk_page.go) if P() is w.talk_page else press(w.move_page.right)); assert P() is k and k.answers["people"]==("Kari",)
press(k.go); pick("Nei"); pick("Tromsø"); pick("1970-årene"); assert "Utsikt" in [b.toolTip() for b in k.buttons]; pick("Familie"); press(k.go) if k.key!="text" else (k.text.setPlainText("Hei"),press(k.go))
assert P() is w.move_page and "lagret" in w.move_page.title.text(); last=files()[-1]; t=G(last); assert (t.people,t.place,t.decade,t.year,t.kind,t.text)==(("Kari",),"Tromsø",1970,0,"Familie","Hei"),t; shot("new")
# next row: the first picture gets all the questions. Many names, a long name, and a file that is in use
go(); finish(made(11)); press(w.yes_button); go()
for n in ("Anne","Bjørn","Christoffer Alexander Johannessen","Dag","Eva","Finn","Guri","Hans","Ida"): type_(n)
shot("many"); assert len(k.buttons)==9; press(k.go); assert k.key=="place"; press(k.unknown); press(k.unknown); pick("Jobbreise"); press(k.unknown); real=T.os.replace
def deny(*a): raise PermissionError("in use")
T.os.replace=deny; k.text.setPlainText("x"); press(k.go); assert P() is k and k.error.isVisible(); shot("in_use"); T.os.replace=real; press(k.go); assert P() is w.scanning_page; t=G(w.saved[-1].name); assert len(t.people)==9 and t.text=="x" and t.trip==""
# a new scan that cannot be saved waits for the questions too
finish(made(12)); press(w.yes_button); go(); new=imaging.new_file
def full(*a): raise OSError(28,"full")
imaging.new_file=full; finish(made(13)); assert P() is k; skip(); assert P() is w.talk_page and "ikke lagret" in title(); imaging.new_file=new; go(); assert P() is w.picture_page; press(w.yes_button)
# skipping, and slides
go(); finish(made(14)); skip(); press(w.discard_button)
press(w.talk_page.other); assert title().startswith("Alle"); press(w.talk_page.go); assert P() is w.move_page; press(w.move_page.left); assert not w.negative
for i in range(21,25):
    go(); skip() if i>21 else None; finish(made(i)); press(w.yes_button)
assert P() is k and not w.scanning; press(k.back); assert P() is w.picture_page and w.slot==4; press(w.yes_button); assert P() is k; skip(); assert P() is w.move_page
# more than four slides, in the cassette with six places. Nothing is asked, the green button is the same as always
m=w.move_page; assert m.other.isVisible() and "bilde 5" in m.other.text() and m.go.text().endswith("Skann bilde 1") and w.cassette.places==4; shot("new_slides")
press(m.other); assert (w.slot,w.length)==(5,5) and m.title.text()=="Flytt kassetten til bilde 5" and w.cassette.places==6 and not m.left.isVisible() and not m.other.isVisible(); shot("slide5")
go(); assert P() is w.scanning_page; finish(made(25)); press(w.discard_button); press(w.talk_page.left); press(w.yes_button); assert P() is k; skip()
assert "bilde 6" in m.other.text() and w.cassette.slot==5; shot("new_slides5"); press(m.other); go(); finish(made(26)); press(w.yes_button); skip()
assert P() is m and not m.other.isVisible() and sorted(w.row)==[1,2,3,4,5,6] and len(w.saved)==6; shot("new_slides6")
# the next ones: four again, skipping the last one, and stopping before it is scanned
go(); assert w.length==4; finish(made(41)); press(w.yes_button); assert w.slot==2 and w.cassette.places==6; press(m.right); skip(); assert P() is m and not m.other.isVisible()
go()
for i in range(42,46):
    finish(made(i))
    if i<45: press(w.yes_button); go(); skip()
press(w.discard_button); press(w.talk_page.other); assert P() is m and "bilde 5" in m.other.text(); press(m.other); assert m.left.isVisible(); press(m.right); assert P() is m and not m.other.isVisible()
press(m.left); assert w.negative and w.cassette.places==6 and not w.long_slides and not m.other.isVisible(); w.show_start(); until(lambda:w.kind_buttons[1].isEnabled()); w.kind_buttons[1].click(); assert w.cassette.places==4; go(); finish(made(51)); press(w.yes_button); press(m.right); skip()
press(w.move_page.right); shot("end"); press(w.talk_page.go); assert w.pages.currentIndex()==0
# changing and finding afterwards
w.show_find(); f=w.find_page; names=[b.text() for b in f.kind.buttons.values()]; assert "Utsikt" in names,names
f.text.setText("nordkapp"); f.search(); assert f.pictures.count()==2; f.text.setText("kjørte fast"); f.search(); assert f.pictures.count()==1
if out: q.processEvents(); w.grab().save(f"{out}/f_find.png")
f.show_grid(multi=True); p=f.pictures; p.selectAll(); w.change_tags(p.chosen()); g=w.tag_page; assert g.fields["people"].value()==("Kari","Per & Pål") and "«bilen»" in g.text.toPlainText()
for i in range(3):
    q.processEvents(); assert w.height()<=int(os.environ.get("H",700)),w.size(); w.grab().save(f"{out}/f_tags{i}.png") if out else None
    if i==1: g.text.setPlainText("Ny tekst")
    if i<2: g.go_next()
g.go_next(); t=G("Negativ 001.jpg"); assert t.text=="Ny tekst" and t.year==1987 and t.trip=="Nordkapp 1987",t
w.change_tags([next(root.glob("*/Negativ 001.jpg"))]); g.decade.press(1990); g.save(); assert (G("Negativ 001.jpg").decade,G("Negativ 001.jpg").year)==(1990,0); g.closed.emit()
# closing in the middle keeps what was answered
w.show_start(); until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); go(); finish(made(31)); press(w.yes_button); go(); pick("Kari"); press(k.go); name=w.saved[-1].name; w.close(); assert G(name).people==("Kari",)
print("min size",w.minimumSizeHint().toTuple(),len(files()),"files"); print("ALL OK")
