# reports: a simulated scan, the question, the folder that is chosen, missing or blocked. APP is the folder with app.py
import os,sys,json,time,tempfile,pathlib,zipfile; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import cv2, numpy as np, app as A, imaging, reports as R
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication,QPushButton
A.Seen.steps=lambda *a:([],"")      # the help does not start by itself here
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
b=pathlib.Path(tempfile.mkdtemp()); out=pathlib.Path(os.environ.get("SHOTS") or b); data=b/"data æ"; data.mkdir(); (data/"logg.txt").write_text("log line"); shared=b/"Delt mappe ø"
w=A.Window(b/"Bilder",data/"c.json",simulate=True); w.resize(1100,700); w.show(); w.PAUSE=0
def until(f,t=120):
    e=time.time()+t
    while not f(): q.processEvents(); time.sleep(.01); assert time.time()<e,"timeout"
def shot(n): q.processEvents(); w.grab().save(str(out/f"rep_{n}.png"))
def find(page,text): return next(x for x in page.findChildren(QPushButton) if x.text().strip()==text)
t=w.talk_page; title=lambda:t.title.text(); P=lambda:w.steps.currentWidget()
# the real path through the worker, with the simulated scanner: the raw scan follows the result
until(lambda:w.kind_buttons[0].isEnabled()); w.kind_buttons[0].click(); w.move_page.go.click(); until(lambda:not w.scanning)
assert P() is w.picture_page and w.result.raw.rgb.dtype==np.uint16, title(); print("raw",w.result.raw.rgb.shape,w.result.raw.ir is not None)
# a known scan, to compare each value afterwards
rng=np.random.default_rng(1); rgb=rng.integers(2000,60000,(40,60,3),np.uint16).repeat(20,0).repeat(20,1); ir=rng.integers(40000,60000,rgb.shape[:2],np.uint16)
w.show_keep(); w.result=imaging.unmirror(imaging.develop_both(SimpleNamespace(rgb=rgb,ir=ir),True)); w.edit(light=1); w.edit(turn=1); shot("keep")
def report(text):
    find(w.keep_side,"Meld fra om bildet").click(); assert P() is w.report_page
    if text=="Rare farger": shot("question")
    find(w.report_page,text or "Hopp over").click(); until(lambda:not title().startswith("Lager"))
left=lambda:sorted((data/"rapporter").glob("*")); there=lambda:sorted(shared.glob("*"))
# nobody has chosen a folder
report("Rare farger"); assert title()=="Rapporten er lagret på denne PC-en" and len(left())==1; shot("waiting"); t.go.click(); assert P() is w.picture_page
z=zipfile.ZipFile(left()[0]); assert z.testzip() is None and sorted(z.namelist())==["ferdig.png","info.json","infrarod.png","logg.txt","raa.png"]
read=lambda n:cv2.imdecode(np.frombuffer(z.read(n),np.uint8),cv2.IMREAD_UNCHANGED)
assert np.array_equal(read("raa.png")[...,::-1],rgb) and np.array_equal(read("infrarod.png"),ir)
assert np.array_equal(read("ferdig.png")[...,::-1],imaging.adjust(w.result.picture,1,1,False))
i=json.loads(z.read("info.json")); assert (i["wrong"],i["light"],i["turns"],i["negative"],i["file"],i["version"])==("Rare farger",1,1,True,"Negativ 001.jpg",A.updates.VERSION); z.close(); print(i)
# choosing it: cancelled, blocked, then chosen. What was waiting is moved
w.show_version(); shot("version"); t.left.click(); assert title()=="Mappe for rapporter" and "Ingen" in t.text.text()
pick=""; A.QFileDialog.getExistingDirectory=lambda *a:pick
t.other.click(); assert R.chosen(data) is None
pick=str(b/"finnes ikke"); t.other.click(); assert "får ikke lagre" in t.text.text() and R.chosen(data) is None
shared.mkdir(); pick=str(shared); t.other.click(); assert R.chosen(data)==shared and str(shared) in t.text.text(); shot("folder"); until(lambda:len(there())==1 and not left())
# skipped, and straight to the folder
w.show_keep(); time.sleep(1.1); report(""); assert title()=="Takk! Rapporten er lagret" and len(there())==2 and not left(); shot("done"); t.go.click()
# the folder is gone: kept here, and the folder is not made again. Later it is back
os.rename(shared,b/"borte"); time.sleep(1.1); report("Uskarpt"); assert title()=="Rapporten er lagret på denne PC-en" and len(left())==1 and not shared.exists(); t.go.click()
w.show_report_folder(); assert "Finner ikke" in t.text.text(); os.rename(b/"borte",shared); assert R.deliver(data) and len(there())==3 and not left()
# moving fails: nothing is lost
w.show_keep(); copy=R.shutil.copyfile
def deny(*a): raise PermissionError("no")
R.shutil.copyfile=deny; time.sleep(1.1); report("Uskarpt"); assert title()=="Rapporten er lagret på denne PC-en" and len(left())==1; R.shutil.copyfile=copy; t.go.click()
# no room: said so, and the picture is still there to keep
png=R.png; R.png=deny; time.sleep(1.1); report("Noe annet"); assert title()=="Rapporten ble ikke laget"; R.png=png; t.go.click(); w.yes_button.click(); assert P() is w.move_page and w.pending
# closing in the middle of a report finishes it
w.back_to_picture(); n=len([x for x in there() if x.suffix==".zip"]); time.sleep(1.1); find(w.keep_side,"Meld fra om bildet").click(); find(w.report_page,"Hopp over").click(); w.close(); assert len([x for x in there() if x.suffix==".zip"])==n+2 and not [x for x in left() if x.suffix==".zip"]
print("ALL OK")
