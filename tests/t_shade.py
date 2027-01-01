# real slide + real infrared, with a mount shadow added like on the Greece slide
import full,cv2,numpy as np,imaging as I,imaging16 as O,types,logging
logging.basicConfig(level=logging.INFO,format="   %(message)s")
p,ir=full.load("slide"); H,W=p.shape[:2]
g=cv2.resize(cv2.imread("/tmp/s16/Lysbilde_018.jpg")[...,::-1],(W,H),interpolation=cv2.INTER_AREA); g=np.ascontiguousarray(g)
y,x=np.mgrid[:H,:W]; edge=np.minimum((H-y)-15*np.clip(1-x/(.45*W),0,1),((W-x)-14*np.clip((y-.8*H)/(.2*H),0,1)))
sh=1/(1+np.exp(-(edge-3)/1.5)); sh=.35+.65*sh; sh[~np.isfinite(sh)]=1
def dev(M,pic,shade,neg=False):
    M.find_frame=lambda rgb,n:(0,rgb.shape[0],0,rgb.shape[1]); M.to_picture=lambda rgb,n,whole=None:cur[0]; M.trim_edges=lambda q:(0,q.shape[0],0,q.shape[1]); M.is_silver_film=lambda a,b:False
    cur=[np.clip(pic*shade[...,None]**.5,0,255).astype(np.uint8)]
    return cur[0],M.develop(types.SimpleNamespace(rgb=full.raw(cur[0],neg),ir=(ir*shade).astype(np.uint16)),neg)
one=np.ones((H,W))
for n,pic in (("greece",g),("dinner",p)):
    for s,l in ((sh,"shaded"),(one,"plain")):
        a,o=dev(I,pic,s); _,q=dev(O,pic,s); print(n,l,"in",a.shape[:2],"1.6",q.shape[:2],"new",o.shape[:2])
        if n=="greece" and s is sh: cv2.imwrite("/tmp/s16/sh.png",cv2.resize(np.vstack([i[-110:,:400] for i in (a,q,o)]+[i[-110:,-400:] for i in (a,q,o)]),None,fx=2.4,fy=2.4)[...,::-1])
pn,irn=full.load("neg"); ir=irn; H,W=pn.shape[:2]; a,o=dev(I,pn,np.ones((H,W)),True); print("negative",a.shape[:2],o.shape[:2])
