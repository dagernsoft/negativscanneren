from t_img import *
def bwfilm(tint=(1,.97,.93),neg=True,g=(1.2,1.17,1.22)):
    grey=p.mean(2,keepdims=True)/255; rng=np.random.default_rng(3)
    v=grey if neg else 1-grey
    raw=58000*np.array(tint)*10**(-np.array(g)*v)*(1+rng.normal(0,.04,p.shape))
    ir=30000*10**(-1.1*v[...,0])
    raw[1673:]=450; raw[:,:18]=450; ir[1673:]=300; ir[:,:18]=300
    return ScanImage(rgb=raw.clip(0,65535).astype(np.uint16),dpi=1800,ir=ir.clip(0,65535).astype(np.uint16))
def grey(o): return bool((o[...,0]==o[...,1]).all() and (o[...,1]==o[...,2]).all())
for n,s,neg,want in [("bw neg",bwfilm(),True,True),("bw slide",bwfilm(neg=False,g=(2,1.97,2.03)),False,True),("colour neg",synth(p)[0],True,False)]:
    o=I.develop(s,neg); print(n,"silver",I.is_silver_film(s.rgb[:1660,30:],s.ir[:1660,30:]),"grey",grey(o),"want",want)
# dull colour negative: weak colours, orange base must stay colour; and a colour slide
dull=p*.12+p.mean(2,keepdims=True)*.88
print("dull colour neg grey",grey(I.develop(synth(dull)[0],True)))
sl=ScanImage(rgb=(60000*(p/255)**2.2).astype(np.uint16),dpi=1800,ir=None); print("colour slide grey",grey(I.develop(sl,False)))
