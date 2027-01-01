# the pages for updating and going back
import os,sys,time,tempfile,pathlib; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,"/tmp/build/Negativscanneren/versions/2.2")
import app as A, updates as U, scanning
from PySide6.QtWidgets import QApplication
A.Seen.steps=lambda *a:([],"")      # the help does not start by itself here
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
def until(f,t=10):
    e=time.time()+t
    while not f(): q.processEvents(); time.sleep(.01); assert time.time()<e,"timeout"
def window(update=None):
    b=pathlib.Path(tempfile.mkdtemp()); w=A.Window(b/"p",b/"c.json",update=update); w.resize(1100,700); w.show(); w.PAUSE=0; return w
def shot(w,n): q.processEvents(); w.grab().save(f"/tmp/poc/u_{n}.png")
w=window(dict(version="2.3",news="Nytt: Programmet kan vise deg rundt.")); shot(w,"offer"); assert w.talk_page.go.text()=="Oppdater nå" and not w.search.isActive()
w.talk_page.other.click(); until(lambda:w.kind_buttons[0].isEnabled()); shot(w,"start"); assert w.pages.currentIndex()==0 and not w.restart; w.close()
U.install=lambda d:False; w=window(dict(version="2.3")); w.talk_page.go.click(); assert not w.restart and w.isVisible(); shot(w,"failed"); w.talk_page.go.click(); assert w.pages.currentIndex()==0
U.others=lambda:(None,None); w.show_version(); shot(w,"only"); assert w.talk_page.other.isHidden() and w.talk_page.right.isHidden()
U.others=lambda:("2.1","2.3"); w.show_version(); shot(w,"version"); done=[]; U.go_back=lambda:done.append("back") or True; U.use_again=lambda v:done.append(v) or True
w.talk_page.other.click(); assert w.restart and not w.isVisible()
w=window(); w.show_version(); w.talk_page.right.click(); assert w.restart and done==["back","2.3"]
U.install=lambda d:True; w=window(dict(version="2.3")); w.talk_page.go.click(); assert w.restart and not w.isVisible(); print("ALL OK")
