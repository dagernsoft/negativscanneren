# presses through the new steps with real pictures, and takes a screenshot of each
import os,sys,time,tempfile,pathlib,glob; os.environ["QT_QPA_PLATFORM"]="offscreen"
sys.path.insert(0,"/tmp/build/Negativscanneren/versions/2.2"); sys.dont_write_bytecode=True
import numpy as np
from PIL import Image
import app as A, imaging, tags as T, scanning
from PySide6.QtWidgets import QApplication,QPushButton
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
base=pathlib.Path(tempfile.mkdtemp()); (base/"xdg").mkdir(); os.environ["XDG_DATA_HOME"]=str(base/"xdg"); root=base/"Bilder æøå"
L=lambda n:np.asarray(Image.open(n).convert("RGB"))
F={k:L(f"/tmp/s15/{v}.jpg")[::2,::2].copy() for k,v in dict(fj1="Negativ_018",fj1b="Negativ_021",fj2="Negativ_019",fj2b="Negativ_020",b1="Negativ_010",b2="Negativ_011",b3="Negativ_012",b4="Negativ_013",s1="Lysbilde_007",s2="Lysbilde_008",s3="Lysbilde_009",s4="Lysbilde_010").items()}
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
queue=[]
W_,H_=int(os.environ.get("W",1180)),int(os.environ.get("H",700)); pre=os.environ.get("PRE","f")
w=A.Window(root,base/"c.json"); w.resize(W_,H_); w.show()
def fake(*a):
    i=queue.pop(0)
    if i=="stop": w.worker.failed.emit(scanning.FAILED); return
    if i=="cancel": w.worker.cancelled.emit(); return
    w.worker.finished.emit(imaging.Result(F[i],np.pad(F[i],((20,20),(30,30),(0,0)),constant_values=250),(20,30)),1800)
w.ask_scan.disconnect(); w.ask_scan.connect(fake)
def until(f,t=10):
    e=time.time()+t
    while not f(): q.processEvents(); time.sleep(.005); assert time.time()<e,"timeout"
seen=set()
def shot(n,at=None):
    if at is not None: w.cassette.at=at
    q.processEvents()
    c=w.steps.currentWidget()
    for b in c.findChildren(QPushButton):
        if b.isVisible() and b.text():
            need=max(b.fontMetrics().horizontalAdvance(x) for x in b.text().replace("&&","&").split("\n"))+(0 if b.icon().isNull() else 30)+(90 if getattr(b,"scan",False) else 0)
            assert need<=b.width()-6,("text cut",n,b.text(),need,b.width())
    w.grab().save(f"/tmp/poc/{pre}_{n}.png"); w.cassette.at=None
def ready(): w.changed_at=0
def scan(*names):
    queue.extend(names); ready(); (w.move_page if w.steps.currentWidget() is w.move_page else w.talk_page).go.click(); until(lambda:not w.scanning)
P=lambda:w.steps.currentWidget()
def press(b): assert b.isVisible() and b.isEnabled(),b.text(); ready(); b.click()
keep=lambda k=None:(press(w.yes_button),press(w.same_kind if k is None else w.kind_choices[k]))
files=lambda:sorted(x.name for x in root.glob("*/*.jpg"))
G=lambda n:next(root.glob(f"*/{n}"))
until(lambda:w.kind_buttons[0].isEnabled()); w.grab().save(f"/tmp/poc/{pre}_start.png"); w.kind_buttons[0].click()
assert P() is w.move_page; shot("insert",1.4); assert w.move_page.right.isHidden()
# too quick a second click does nothing
w.move_page.go.click(); assert not w.scanning; print("double-click ignored")
scan("fj1"); assert w.sides.currentWidget() is w.keep_side and files()==["Negativ 001.jpg"]; shot("keep")
press(w.edit_buttons[0]); press(w.undo_button); press(w.edit_buttons[3]); assert "resten av raden" in w.note.text() or print(w.note.text())
press(w.undo_button); shot("keep2"); press(w.yes_button); assert w.same_kind.isHidden(); shot("kind1"); press(w.kind_choices["Familie"])
assert P() is w.move_page and T.read(G("Negativ 001.jpg")).kind=="Familie" and w.slot==2; shot("move",1.5); shot("move_b",3)
# back to the picture, change the category
press(w.move_page.left); assert w.slot==1 and w.saved==[] and P() is w.picture_page; keep("Jobbreise"); assert T.read(G("Negativ 001.jpg")).kind=="Jobbreise" and len(w.saved)==1
# forgot to move the cassette
scan("fj1b"); assert w.sides.currentWidget() is w.twice_side; shot("twice"); press(w.twice_go); assert files()==["Negativ 001.jpg"] and w.slot==2 and P() is w.move_page and w.move_page.left.isHidden()
# a similar photo is not a repeat; discard, undo, discard, rescan (the same picture, on purpose)
scan("fj2"); assert w.sides.currentWidget() is w.keep_side; press(w.discard_button); assert P() is w.talk_page and len(files())==1; shot("gone")
press(w.talk_page.left); assert len(files())==2 and not w.discarded; press(w.discard_button); scan("fj2b"); assert w.sides.currentWidget() is w.keep_side
press(w.edit_buttons[2]); press(w.yes_button); shot("kind2"); assert w.same_kind.text().endswith("Jobbreise"); press(w.same_kind); w.save_pending(); im=Image.open(G("Negativ 002.jpg")); assert im.height>im.width and T.read(G("Negativ 002.jpg")).kind=="Jobbreise"
# stopped and cancelled
scan("stop"); assert P() is w.talk_page and w.slot==3; shot("stop"); scan("cancel"); assert w.talk_page.title.text()=="Skanningen er avbrutt"
scan("b1"); press(w.discard_button); press(w.talk_page.other); assert w.slot==4 and w.row[3] is None; shot("move4",1.5)
press(w.move_page.left); assert P() is w.talk_page and w.slot==3; press(w.talk_page.other)
scan("b2"); keep(); assert P() is w.talk_page and len(w.saved)==3; shot("full"); press(w.talk_page.other); assert w.slot==5; shot("move5",1.5)
press(w.move_page.left); assert w.slot==4; keep(); assert w.slot==5
# not more after all
press(w.move_page.right); assert P() is w.place_page; shot("place1"); press([b for b in w.place_page.findChildren(QPushButton) if b.text().strip()=="Tilbake"][0]); assert P() is w.move_page; press(w.move_page.right)
w.place_edit.setText(" tromsø "); ready(); w.place_edit.returnPressed.emit(); assert P() is w.year_page; shot("year"); press(w.years[1970])
t=[T.read(x) for x in w.saved]; assert all((x.kind,x.place,x.decade)==("Jobbreise","tromsø",1970) for x in t) and len(t)==3; shot("new_a",1.2); shot("new_b",2.7); shot("new_c",5.7)
# next row: forgot to change it
scan("b2"); assert w.sides.currentWidget() is w.twice_side; shot("twice_row"); press(w.twice_new); keep(); assert w.row_bar.length==4
scan("b3"); assert w.sides.currentWidget() is w.keep_side; keep(); scan("b4"); assert w.sides.currentWidget() is w.keep_side; keep()
press(w.move_page.right); assert w.same_row.isVisible(); shot("place2"); press(w.same_row); assert all(T.read(x).place=="tromsø" for x in w.saved)
assert w.move_page.left.text().strip()=="Bytt til lysbilder"; press(w.move_page.left); assert not w.negative and w.slot==1 and w.saved==[] and P() is w.move_page; shot("switched",1.4)
scan("s1"); assert w.path.name.startswith("Lysbilde"); press(w.yes_button); press(w.same_kind); press(w.move_page.right); press(w.same_row); assert T.read(G("Lysbilde 001.jpg")).place=="tromsø"; shot("s_new2",2.7); assert w.move_page.left.text().strip()=="Bytt til negativer"; press(w.move_page.left); assert w.negative; shot("switched2",1.4); press(w.move_page.left); until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); scan("b1"); keep(); press(w.move_page.right); press(w.same_row)
press(w.move_page.right); shot("end"); press(w.talk_page.go); assert w.pages.currentIndex()==0
# slides: no question about a longer row
until(lambda:w.kind_buttons[1].isEnabled()); w.kind_buttons[1].click(); shot("s_insert",1.4)
for n in ("s1","s2","s3","s4"):
    scan(n); assert w.sides.currentWidget() is w.keep_side,n; keep()
    if n=="s2": shot("s_move",1.5)
assert P() is w.place_page; press([b for b in w.place_page.findChildren(QPushButton) if b.text().strip()=="Vet ikke"][0]); press(w.years[0]); assert w.last_tags==("tromsø",1970); shot("s_new",2.7)
press(w.move_page.right); press(w.talk_page.go)
# an error while tagging: asked again, then moves on
until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); scan("fj1"); real=T.os.replace
def deny(*a): raise PermissionError("in use")
press(w.yes_button); T.os.replace=deny; press(w.same_kind); assert w.kind_error.isVisible(); shot("kind_err"); press(w.same_kind); assert P() is w.move_page; T.os.replace=real
print(len(files()),"files; min size",w.minimumSizeHint().toTuple(),"focus",type(w.focusWidget()).__name__); w.close(); print("ALL OK")
