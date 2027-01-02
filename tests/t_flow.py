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
w=A.Window(root,base/"c.json"); w.resize(int(os.environ.get("W",1240)),int(os.environ.get("H",700))); w.show()
w.ask_scan.disconnect(); asked=[]; w.ask_scan.connect(lambda *a:asked.append(a))
R=lambda p:imaging.Result(p,np.pad(p,((20,20),(30,30),(0,0)),constant_values=250),(20,30))
def finish(p,infrared=False): w.worker.progress.emit(100); w.worker.finished.emit(R(p),1800,infrared); q.processEvents()
def cleaned(p=None,why=""): w.worker.cleaned.emit(None if p is None else R(p),why); q.processEvents()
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
    if out: w.grab().save(f"{out}/f_{n}.png")
P=lambda:w.steps.currentWidget()
def press(b): assert b.isVisible() and b.isEnabled(),b.text(); w.changed_at=0; b.click(); q.processEvents()
def go(): press((w.move_page if P() is w.move_page else w.talk_page).go)
files=lambda:sorted(x.name for x in root.glob("*/*.jpg"))
G=lambda n:T.read(next(root.glob(f"*/{n}")))
title=lambda:w.talk_page.title.text()
until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); assert P() is w.move_page
w.move_page.go.click(); assert not asked; print("double-click ignored")
# picture 1: it is shown and saved at once, and nothing is asked
strip=w.clean_strip; text=lambda:w.clean_text.text()
go(); assert P() is w.scanning_page and w.scanning; w.worker.progress.emit(40); q.processEvents(); assert w.bar.value()==40; shot("scanning"); finish(made(1),True)
assert P() is w.picture_page and files()==["Negativ 001.jpg"] and w.cleaning and strip.isVisible() and "stå i ro" in text(); w.worker.progress.emit(30); q.processEvents(); assert w.clean_bar.value()==30; shot("keep_cleaning")
# what he changes while the scanner works is still there afterwards, also in the file, and Angre works
before=w.preview.geometry(); press(w.edit_buttons[0]); press(w.edit_buttons[2]); w.preview.zoom=2.0; w.preview.settle(); spot=w.preview.spot()
new1=np.clip(made(1).astype(int)+15,0,255).astype(np.uint8); cleaned(new1); im=np.asarray(Image.open(next(root.glob("*/Negativ 001.jpg")))).astype(int); want=imaging.adjust(new1,1,1).astype(int)
assert im.shape==want.shape and abs(im-want).mean()<2 and (w.light,w.turns)==(1,1) and "er fjernet" in text() and w.clean_bar.isHidden() and w.preview.geometry()==before; assert np.allclose(w.preview.spot()[0],spot[0]) and not w.save_timer.isActive(); shot("keep")
press(w.undo_button); assert (w.light,w.turns)==(1,0); press(w.yes_button); assert P() is w.move_page and w.slot==2; shot("move")
press(w.move_page.left); assert P() is w.picture_page and w.slot==1 and not w.saved; press(w.yes_button)
# Behold before the scanner is finished: it must not ask for the cassette to be moved yet
go(); finish(made(2),True); press(w.edit_buttons[2]); press(w.yes_button); assert P() is w.scanning_page and w.cleaning and not w.saved[1:] and w.cancel_button.isHidden(); w.worker.progress.emit(60); q.processEvents(); assert w.bar.value()==60; shot("wait")
new2=np.clip(made(2).astype(int)+15,0,255).astype(np.uint8); cleaned(new2); assert P() is w.move_page and w.slot==3 and len(w.saved)==2; im=np.asarray(Image.open(next(root.glob("*/Negativ 002.jpg")))).astype(int); assert im.shape[0]>im.shape[1] and abs(im-imaging.adjust(new2,0,1).astype(int)).mean()<2
# the original was chosen: it stays chosen
press(w.move_page.left); press(w.view_button); press(w.keep_button); w.cleaning=True; cleaned(new2); assert w.original and w.view; press(w.view_button); press(w.keep_button); assert not w.original; press(w.yes_button)
# the cassette was not moved. The scanner is stopped first
go(); assert w.cancel_button.isVisible(); finish(again(new2),True); assert w.sides.currentWidget() is w.twice_side; shot("twice"); press(w.twice_go); assert w.worker.cancel.is_set() and P() is w.scanning_page and "stopper" in w.scanning_title.text(); shot("stopping"); w.worker.progress.emit(70); q.processEvents(); cleaned(); assert P() is w.move_page and w.slot==3 and len(files())==2
# discard stops the scanner. Scanning again waits until it has stopped
go(); assert not w.worker.cancel.is_set(); finish(made(3),True); n=len(asked); press(w.discard_button); assert title()=="Bilde 3 er forkastet" and w.worker.cancel.is_set(); go(); assert P() is w.scanning_page and len(asked)==n and w.worker.cancel.is_set(); cleaned(); assert len(asked)==n+1 and not w.worker.cancel.is_set() and w.scanning and w.scanning_title.text()=="Skanner bilde 3"
# discard and undo: the picture comes back, and it says that the dust is still there
finish(made(3),True); press(w.discard_button); cleaned(); assert P() is w.talk_page; press(w.talk_page.left); assert P() is w.picture_page and len(files())==3 and "ikke fjernet" in text(); shot("taken_back"); press(w.discard_button)
# it was finished just before Forkast: the clean one is what comes back
go(); finish(made(3),True); press(w.discard_button); cleaned(made(3)); assert len(files())==2; press(w.talk_page.left); assert len(files())==3 and "er fjernet" in text(); press(w.yes_button); assert P() is w.move_page and w.slot==4
# the infrared fails: the picture is kept, and he is told, before and after Behold
go(); finish(made(4),True); cleaned(None,scanning.NOT_CLEANED); assert P() is w.picture_page and "ikke fjernet" in text() and "Slå den av" in w.note.text(); shot("failed_keep"); w.cleaning=True; press(w.yes_button); cleaned(None,scanning.NOT_CLEANED)
assert P() is w.talk_page and title()=="Støv og riper ble ikke fjernet" and len(files())==4; shot("failed_wait"); go(); assert title().startswith("Alle bildene") and len(w.saved)==4; press(w.talk_page.other)
# the scan itself stops, or is cancelled
for how in ("stop","cancel"):
    go(); 
    if how=="stop": w.worker.failed.emit(scanning.FAILED)
    else: press(w.cancel_button); assert w.worker.cancel.is_set() and w.message.text()=="Avbryter …"; w.worker.progress.emit(50); q.processEvents(); assert w.message.text()=="Avbryter …"; w.worker.cancelled.emit()
    q.processEvents(); assert P() is w.talk_page and title()==("Skanningen stoppet" if how=="stop" else "Skanningen er avbrutt") and w.slot==5
# without infrared nothing is waited for: black-and-white film, or dust removal is not chosen
go(); finish(made(5)); assert not strip.isVisible() and w.preview.geometry()==before; press(w.yes_button); assert P() is w.talk_page and title().startswith("Alle"); press(w.talk_page.go); assert P() is w.move_page and "lagret" in w.move_page.title.text(); shot("new")
assert T.read(next(root.glob("*/Negativ 001.jpg")))==T.Tags()
# a picture that cannot be saved. The clean one is there when he tries again, and leaving waits for the scanner
new=imaging.new_file
def full(*a): raise OSError(28,"full")
go(); imaging.new_file=full; finish(made(12),True); assert P() is w.talk_page and "ikke lagret" in title(); cleaned(made(13)); assert P() is w.talk_page and w.path is None; imaging.new_file=new; go(); assert P() is w.picture_page and w.result.picture.mean()==made(13).mean(); press(w.yes_button)
go(); imaging.new_file=full; finish(made(14),True); press(w.talk_page.left); assert P() is w.scanning_page; cleaned(); assert P() is w.move_page; imaging.new_file=new
# the file is in use when the clean picture comes, after Behold: he is told, and can try again
real=imaging.save
def deny(*a): raise PermissionError("in use")
go(); finish(made(15),True); press(w.yes_button); imaging.save=deny; cleaned(made(16)); assert P() is w.picture_page and "ikke lagret" in w.note.text() and not w.saved; imaging.save=real; press(w.yes_button); assert P() is w.move_page and len(w.saved)==1
# slides. More than four, in the cassette with six places: the green button is the same as always
press(w.move_page.right); press(w.move_page.left); assert not w.negative
for i in range(21,25): go(); finish(made(i),True); cleaned(made(i)); press(w.yes_button)
m=w.move_page; assert P() is m and m.other.isVisible() and "bilde 5" in m.other.text() and m.go.text().endswith("Skann bilde 1") and w.cassette.places==4; shot("new_slides")
press(m.other); assert (w.slot,w.length)==(5,5) and m.title.text()=="Flytt kassetten til bilde 5" and w.cassette.places==6 and not m.other.isVisible(); press(m.left); assert w.slot==4 and P() is w.picture_page; press(w.yes_button); assert w.slot==5; shot("slide5")
go(); finish(made(25)); press(w.discard_button); press(w.talk_page.left); press(w.yes_button)
assert "bilde 6" in m.other.text() and w.cassette.slot==5; press(m.other); go(); finish(made(26)); press(w.yes_button)
assert P() is m and not m.other.isVisible() and sorted(w.row)==[1,2,3,4,5,6] and len(w.saved)==6; shot("new_slides6")
go(); assert w.length==4; finish(made(41)); press(w.yes_button); assert w.slot==2 and w.cassette.places==6; press(m.right); assert P() is m and not m.other.isVisible()
go()
for i in range(42,46):
    finish(made(i))
    if i<45: press(w.yes_button); go()
press(w.discard_button); press(w.talk_page.other); assert P() is m and "bilde 5" in m.other.text(); press(m.other); assert m.left.isVisible(); press(m.right); assert P() is m and not m.other.isVisible()
press(m.left); assert w.negative and w.cassette.places==6 and not w.long_slides; w.show_start(); until(lambda:w.kind_buttons[1].isEnabled()); w.kind_buttons[1].click(); assert w.cassette.places==4; go(); finish(made(51)); press(w.yes_button); press(m.right)
press(w.move_page.right); shot("end"); press(w.talk_page.go); assert w.pages.currentIndex()==0
# tags from before are kept when the clean picture is saved over the first one, and can still be changed
T.write(next(root.glob("*/Negativ 001.jpg")),T.Tags(people=("Kari",),place="Nordkapp",year=1987,decade=1980,text="Vi kjørte oss fast"))
w.show_find(); f=w.find_page; f.text.setText("nordkapp kari"); f.search(); assert f.pictures.count()==1
f.show_grid(multi=True); p=f.pictures; p.selectAll(); w.change_tags(p.chosen()); g=w.tag_page; assert g.fields["people"].value()==("Kari",)
g.go_next(); g.text.setPlainText("Ny tekst"); g.go_next(); g.go_next(); t=G("Negativ 001.jpg"); assert t.text=="Ny tekst" and t.year==1987,t; g.closed.emit()
w.show_start(); until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); go(); finish(made(31),True); T.write(w.path,T.Tags(place="Oslo")); cleaned(made(32)); assert T.read(w.path).place=="Oslo"
# closing while the scanner looks for dust: what he changed is in the file
press(w.yes_button); go(); finish(made(33),True); press(w.edit_buttons[2]); press(w.yes_button); name=w.path; w.close(); assert w.worker.cancel.is_set() and (lambda im:im.height>im.width)(Image.open(name))
print("min size",w.minimumSizeHint().toTuple(),len(files()),"files"); print("ALL OK")
