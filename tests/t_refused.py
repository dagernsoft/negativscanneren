# Windows refuses to save in the pictures folder
import os,sys,tempfile,pathlib; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import numpy as np, app as A, imaging, scanning, tags as T, builtins
from PySide6.QtWidgets import QApplication
A.Seen.steps=lambda *a:([],"")      # the help does not start by itself here
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
b=pathlib.Path(tempfile.mkdtemp()); w=A.Window(b/"p",b/"c.json"); w.resize(1100,700); w.show(); w.PAUSE=0
pic=np.random.default_rng(1).integers(0,255,(40,60,3),np.uint8).repeat(20,0).repeat(20,1)
w.ask_scan.disconnect(); w.ask_scan.connect(lambda *a:w.on_finished(imaging.Result(pic,pic,(0,0)),1800))
blocked=None; save0,mk0,try0=Im=(imaging.save,imaging.new_file,imaging.try_folder)
def guard(f):
    def g(*a):
        if blocked: raise blocked
        return f(*a)
    return g
imaging.save,imaging.new_file,imaging.try_folder=map(guard,(save0,mk0,try0))
out=os.environ.get("SHOTS") or str(b)
files=lambda:sorted(x.name for x in (b/"p").rglob("*.*")) if (b/"p").exists() else []
def shot(n): q.processEvents(); w.grab().save(f"{out}/r_{n}.png")
P=lambda:w.steps.currentWidget(); t=w.talk_page; title=lambda:t.title.text()
# before the first scan
blocked=PermissionError(13,"no"); w.begin(True); assert P() is t and title()=="Bildene kan ikke lagres" and "pythonw.exe" in t.text.text(); shot("before")
t.go.click(); assert P() is t; blocked=None; t.go.click(); assert P() is w.move_page and files()==[]
# after a scan: nothing is called saved, and the scan is kept
for e in (PermissionError(13,"no"),FileNotFoundError(2,"no"),OSError(28,"full")):
    blocked=e; w.scan(); assert P() is t and title()=="Bilde 1 er ikke lagret ennå" and files()==[] and w.result is not None and not w.row
    assert ("Disken er full" in t.text.text())==(e.errno==28); shot(f"after{e.errno}"); t.go.click(); assert P() is t
    if e.errno==28: break
    t.left.click(); assert w.pages.currentIndex()==0 and w.result is None; blocked=None; w.begin(True)
blocked=None; t.go.click(); assert P() is w.picture_page and files()==["Negativ 001.jpg"]; print("saved after trying again")
# a change that is refused cannot be kept by accident
blocked=PermissionError(13,"no"); w.edit(turn=1); w.yes_button.click(); assert w.sides.currentWidget() is w.keep_side and "ikke lagret" in w.note.text(); shot("change")
blocked=None; w.yes_button.click(); assert P() is w.move_page; from PIL import Image
f=next((b/"p").rglob("*.jpg")); im=Image.open(f); assert im.height>im.width and w.slot==2
# undoing a discard that is refused
w.move_page.go.click(); w.ask_page.answers["kind"]="Familie"; w.answered(); assert T.read(f).kind=="Familie"; w.twice_new.click() if w.sides.currentWidget() is w.twice_side else None
w.discard_button.click(); assert P() is t; blocked=PermissionError(13,"no"); t.left.click(); assert w.sides.currentWidget() is w.keep_side and len(files())==1; w.yes_button.click(); assert w.sides.currentWidget() is w.keep_side
blocked=None; w.yes_button.click(); assert P() is w.move_page and len(files())==2
w.close(); print("ALL OK")
