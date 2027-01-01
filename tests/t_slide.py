from pairs import *
import imaging as I, time, logging; logging.basicConfig(level=logging.INFO,format="   %(message)s")
from pyopticfilm.image import ScanImage
crops={(1,6):(250,250),(2,5):(700,1000),(3,4):(900,500)}
for a in (0.05,0.15):
  T=[]
  for (c,r),(x,y) in crops.items():
    A,B,_,_=pair(c,r); rng=np.random.default_rng(1)
    raw=(60000*(B/255.)**2.2+30)
    # true dust: small spots that the first filter removed, darker than their surroundings
    g=B.max(2).astype(np.float32); drop=np.clip(np.log((A.max(2)+4.)/(g+4)),0,3); m=(drop>.12).astype(np.uint8)
    n,l,st,_=cv2.connectedComponentsWithStats(m); ok=(st[:,4]<260)&(st[:,4]>1); ok[0]=False; true=ok[l]
    V=np.log(raw+100); film=np.log(60000.)
    ir=30000*np.exp(a*(V@np.array([.8,.15,.05])-film)); ir*=np.exp(-.5*drop*true); ir=cv2.GaussianBlur(ir,(0,0),.8)*(1+rng.normal(0,.008,ir.shape))
    s=ScanImage(rgb=raw.clip(0,65535).astype(np.uint16),dpi=1800,ir=ir.clip(0,65535).astype(np.uint16))
    t=time.time(); fil=I.develop(s,False); el=time.time()-t; s2=ScanImage(rgb=s.rgb,dpi=1800,ir=None); un=I.develop(s2,False)
    ch=np.abs(fil.astype(int)-un).max(2)>12; print((c,r),"follow",a,"changed %.2f%% sec %.1f"%(ch.mean()*100,el))
    q=np.s_[y:y+450,x:x+650]; T.append(np.hstack([B[q],un[q],fil[q]]))
  Image.fromarray(np.vstack(T)).save(f"/tmp/poc/sl{a}.png")
T=[]
for n in (6,5,4):
    B=load(n); s=ScanImage(rgb=(60000*(B/255.)**2.2+30).astype(np.uint16),dpi=1800,ir=None); o=I.develop(s,False)
    f=lambda im:np.asarray(Image.fromarray(im).resize((900,590))); T.append(np.hstack([f(B),f(o)]))
Image.fromarray(np.vstack(T)).save("/tmp/poc/slc.png")
