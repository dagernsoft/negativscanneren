import os,sys,tempfile,pathlib,hashlib; sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app")); sys.dont_write_bytecode=True
import numpy as np, imaging, tags as T
from PIL import Image
r=pathlib.Path(tempfile.mkdtemp())/"Bilder æ"; a=(np.random.default_rng(0).random((300,400,3))*255).astype(np.uint8)
ps=[]
for i in range(3): p=imaging.new_file(r,True); imaging.save(a,p,1800); ps.append(p)
px=lambda p: hashlib.md5(np.asarray(Image.open(p)).tobytes()).hexdigest()
def tail(p): d=p.read_bytes(); return hashlib.md5(d[T._segments(d)[1]:]).hexdigest()
b=px(ps[0]),tail(ps[0]); lib=T.Library(r,r.parent/"c.json"); lib.refresh()
assert T.read(ps[0])==T.Tags()
assert not lib.update(ps,kind="Jobbreise",place="Tromsø <&>",keywords=("båt","møte"),decade=1970,part="Sent")
assert (px(ps[0]),tail(ps[0]))==b, "picture changed"
t=T.read(ps[0]); print(t.words(), Image.open(ps[0]).info["dpi"])
lib.update(ps[:1],company="Statoil",decade=1980,part=""); print(T.read(ps[0]).words(),T.read(ps[1]).words())
im=Image.open(ps[0]); e=im.getexif(); print(e[T.XP_KEYWORDS] if isinstance(e[T.XP_KEYWORDS],str) else bytes(e[T.XP_KEYWORDS]).decode("utf-16-le"))
raw=T._segments(ps[0].read_bytes())[0]; ex=[c for m,c in raw if c.startswith(T.EXIF_HEAD)]; assert len(ex)==1 and len([c for m,c in raw if c.startswith(T.XMP_HEAD)])==1
import struct; tf=ex[0][6:]; en="<" if tf[:2]==b"II" else ">"; o=struct.unpack(en+"I",tf[4:8])[0]; n=struct.unpack(en+"H",tf[o:o+2])[0]
print("exif entries",[tuple(struct.unpack(en+"HHI",tf[o+2+12*i:o+10+12*i])) for i in range(n)], "(40094 should be type 1)")
# a tag and a rating added by another program survive
d=ps[1].read_bytes().replace(b"</rdf:Bag>",b"<rdf:li>Annet</rdf:li></rdf:Bag>")
seg,rest=T._segments(ps[1].read_bytes())
new=[(m,c.replace(b"</rdf:Bag>",b"<rdf:li>Annet</rdf:li></rdf:Bag>").replace(b"</rdf:Description>",b'<q:Rating xmlns:q="http://ns.adobe.com/xap/1.0/">4</q:Rating></rdf:Description>') if c.startswith(T.XMP_HEAD) else c) for m,c in seg]
ps[1].write_bytes(b"\xff\xd8"+b"".join(struct.pack(">BBH",255,m,len(c)+2)+c for m,c in new)+ps[1].read_bytes()[rest:])
lib.update([ps[1]],place="Oslo"); x=ps[1].read_bytes()[:5000]; assert b"Annet" in x and b"Rating" in x and b"Troms" not in x; assert px(ps[1])==b[0]
print(lib.used("place"),lib.spelling("place","  oslo "),lib.used("keywords"))
f=lambda **k:[p.name for p in lib.find(**k)]
print(f(text="oslo"),f(text="jobb båt"),f(decade=1980),f(decade=1970),f(decade=0),f(text="zz"))
l2=T.Library(r,r.parent/"c.json"); assert l2.known==lib.known
# names, trip, year and text, and what Windows shows as the title
title=lambda p:Image.open(p).getexif().get(T.XP_TITLE)
words="Bilen stoppet; «æøå», & <alt>"; lib.update(ps[:1],people=("Kari","Per"),trip="Portugal 1987",decade=1980,year=1987,text=words); t=T.read(ps[0]); assert (t.people,t.trip,t.year,t.text,t.period())==(("Kari","Per"),"Portugal 1987",1987,words,"1987") and px(ps[0])==b[0]
assert words in (title(ps[0]) if isinstance(title(ps[0]),str) else bytes(title(ps[0])).decode("utf-16-le")); assert lib.used("people")==["Kari","Per"] and len(lib.find("stoppet per portugal"))==1; assert T.Library(r,r.parent/"c.json").known==lib.known
lib.update(ps[:1],text=""); assert not title(ps[0]); assert T.tidy_text(" a;\n b\x07 ")=="a; b"
lib.update(ps,kind="",place="",company="",keywords=(),decade=0,part="",people=(),trip="",year=0); assert T.read(ps[0])==T.Tags(); assert px(ps[0])==b[0]
assert T.tidy(" a;b,  c\n")=="a b c"
print(sorted(x.name for x in ps[0].parent.iterdir()),"ok")
