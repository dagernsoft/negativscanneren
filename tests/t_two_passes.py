# The worker with a made-up scanner: first the picture, then the infrared, stopped, failing, and black-and-white film
import os,sys,pathlib,threading,tempfile; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import cv2, numpy as np, imaging, scanning
from types import SimpleNamespace as N
from PySide6.QtCore import QCoreApplication
from pyopticfilm import ScanImage
from pyopticfilm.exceptions import ScanCancelled
q=QCoreApplication([]); rng=np.random.default_rng(1); H,W=900,1300
scene=cv2.resize(rng.uniform(.15,.9,(7,10,3)).astype(np.float32),(W,H),interpolation=cv2.INTER_CUBIC).clip(.05,1)
dust=np.zeros((H,W),np.float32)
for _ in range(25): cv2.circle(dust,tuple(int(v) for v in rng.integers((150,150),(W-150,H-150))),3,1,-1)
shade=lambda a:(a*(1-.8*dust[...,None])*60000).clip(300,65535).astype(np.uint16)
colour=shade(scene*np.array([1,.55,.3],np.float32)); grey=shade(scene.mean(axis=2,keepdims=True).repeat(3,2)*np.array([1,.95,.9],np.float32))
ir=((1-.7*dust)*50000+rng.normal(0,150,(H,W))).astype(np.uint16)
class Scanner:
    model=N(supports_infrared=True,mirror_x=False)
    def __init__(s,rgb): s.rgb,s.did,s.at_infrared=rgb,[],lambda cancel:None
    def park(s): s.did.append("park")
    def close(s): s.did.append("close")
    def scan(s,*,resolution,mode,cancel,progress):
        s.did.append(mode); progress(.5)
        if mode=="infrared": s.at_infrared(cancel); return ScanImage(rgb=s.rgb,dpi=resolution,ir=ir)
        return ScanImage(rgb=s.rgb,dpi=resolution)
def run(rgb,clean=True,negative=True,at=None,after_first=None):
    data=pathlib.Path(tempfile.mkdtemp()); w=scanning.ScannerWorker(data=data); s=Scanner(rgb); w._open=lambda:s; w._scanner=s; got=[]
    w.finished.connect(lambda r,d,i:(got.append(("finished",r,i)),after_first and after_first(w))); w.cleaned.connect(lambda r,t:got.append(("cleaned",r,t)))
    w.failed.connect(lambda t:got.append(("failed",t))); w.cancelled.connect(lambda:got.append(("cancelled",)))
    if at: s.at_infrared=at
    w.scan(negative,clean,False); return got,s.did,data
# colour: shown first with its dust, then without. The same frame, light and colours, and the same result as in one go
got,did,data=run(colour); assert [g[0] for g in got]==["finished","cleaned"] and got[0][2] is True and did==["color","park","infrared","park"],(got,did)
a,b=got[0][1],got[1][1]; assert a.raw.ir is None and b.raw.ir is not None and a.at==b.at and np.array_equal(a.original,b.original) and not np.array_equal(a.picture,b.picture)
d=imaging.unmirror(N(original=dust[...,None].repeat(3,2),picture=dust[...,None].repeat(3,2),at=(0,0),_replace=lambda **k:N(**k))).picture[...,0]; y,x=a.at; h,w_=a.picture.shape[:2]; d=d[y:y+h,x:x+w_]>0
calm=lambda p:float(np.abs(p.astype(int)-cv2.medianBlur(p,21)).max(axis=2)[d].mean()); print("dust before and after",round(calm(a.picture)),round(calm(b.picture))); assert calm(a.picture)>40 and calm(b.picture)<12
same=imaging.unmirror(imaging.develop_both(ScanImage(rgb=colour,dpi=1800,ir=b.raw.ir),True)); assert np.array_equal(same.picture,b.picture) and same.at==b.at; assert (data/"siste-skann.zip").exists()
# not chosen
got,did,_=run(colour,clean=False); assert len(got)==1 and got[0][2] is False and did==["color"]
# black-and-white negative: cleaned at once, without the infrared. A grey slide still needs it, because colour film can be grey too
got,did,data=run(grey); assert len(got)==1 and got[0][2] is False and did==["color"] and got[0][1].grey and not (data/"siste-skann.zip").exists()
got,did,_=run(grey,negative=False); assert got[0][2] is True and "infrared" in did
# stopped in the middle, and before it has started
def stop(cancel): cancel.set(); raise ScanCancelled("x")
got,did,_=run(colour,at=stop); assert got[1]==("cleaned",None,"") and "close" not in did and len(got)==2
got,did,_=run(colour,after_first=lambda w:w.cancel.set()); assert got[1]==("cleaned",None,"") and did==["color"]
# it fails: one message, and the scanner is opened again the next time
def fail(cancel): raise OSError("usb")
got,did,_=run(colour,at=fail); assert got[1]==("cleaned",None,scanning.NOT_CLEANED) and did[-1]=="close" and len(got)==2
print("ALL OK")
