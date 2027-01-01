# the update itself: signatures, downloads, unpacking, going back, and start.py with real processes
import sys,json,shutil,tempfile,pathlib,subprocess,base64,time,os
sys.dont_write_bytecode=True; SRC=pathlib.Path("/tmp/build/Negativscanneren"); SELF=pathlib.Path(__file__).parent
base=pathlib.Path(tempfile.mkdtemp()); sys.path.insert(0,str(SRC)); sys.path.insert(0,str(SRC/"versions/2.2"))
import updates as U, start as S
def key(n):
    p=base/f"{n}.pem"; subprocess.run(["openssl","genpkey","-algorithm","ed25519","-out",p],check=True)
    return p,base64.b64encode(subprocess.run(["openssl","pkey","-in",p,"-pubout","-outform","DER"],check=True,capture_output=True).stdout[-32:]).decode()
good,pub=key("good"); evil,epub=key("evil"); mine=U.KEYS[0]; U.KEYS=(pub,)
def release(v,k=good,p=pub,out=None):
    a=base/f"src-{v}-{k.stem}"; shutil.copytree(SRC/"versions/2.2",a,ignore=shutil.ignore_patterns("__pycache__","ok")); f=a/"updates.py"
    f.write_text(f.read_text().replace('VERSION = "2.2"',f'VERSION = "{v}"').replace(mine,p)); o=base/f"out-{v}-{k.stem}"
    subprocess.run([sys.executable,SELF/"../tools/release.py",a,k,o,"Nytt: prøve"],check=True,stdout=subprocess.DEVNULL); return o
r=release("2.3"); asked=[]
def server(o,v="2.3",change=lambda n,d:d):
    def get(url,limit):
        asked.append(url); n=url.split("/")[-1]; assert url in (U.SITE+"latest/download/oppdatering.json",U.SITE+f"download/v{v}/oppdatering-{v}.zip"),url
        return change(n,(o/n).read_bytes())
    return get
fresh=lambda:pathlib.Path(tempfile.mkdtemp(dir=base))
def refused(get):
    d=fresh()
    try: U.look(d,get)
    except ValueError as e: assert not list(d.iterdir()) and U.ready(d) is None; return str(e)
    raise AssertionError("accepted")
print("other key:",refused(server(release("2.3",evil,epub))))
print("changed zip:",refused(server(r,change=lambda n,d:d[:-1]+b"x" if n.endswith("zip") else d)))
print("changed text:",refused(server(r,change=lambda n,d:d.replace(b"2.3",b"9.9") if n.endswith("json") else d)))
print("not an update:",refused(lambda u,l:b"<html>login</html>"))
d=fresh(); assert U.look(d,server(r)) and U.ready(d)["version"]=="2.3"; n=len(asked); assert not U.look(d,server(r)) and len(asked)==n+1; print("downloaded once")
b=(d/"ny.zip").read_bytes(); (d/"ny.zip").write_bytes(b[:500]); assert U.ready(d) is None; assert U.look(d,server(r)) and U.ready(d); print("broken file on disk is fetched again")
assert not U.look(fresh(),server(release("2.2"),"2.2")) and not U.look(fresh(),server(release("2.1.9"),"2.1.9")); print("same or older is not used")
# installing, and going back
V=fresh()/"versions"; V.mkdir(); shutil.copytree(SRC/"versions/2.2",V/"2.2",ignore=shutil.ignore_patterns("__pycache__","ok"))
assert U.others(V)==(None,None) and U.install(d,V) and [f.name for f in S.usable(V)]==["2.3","2.2"] and U.install(d,V)
assert (V/"2.3/icons/back.png").read_bytes()==(SRC/"versions/2.2/icons/back.png").read_bytes()
(V/"2.3/bad").write_text(""); assert not U.install(d,V) and U.others(V)==(None,"2.3") and [f.name for f in S.usable(V)]==["2.2"]; assert U.use_again("2.3",V) and S.usable(V)[0].name=="2.3"
V2=fresh(); (V2/"blocked").write_text(""); assert not U.install(d,V2/"blocked"); print("install, go back, use again, no write access: ok")
# start.py with versions that work, crash, hang
def setup(**apps):
    root=fresh(); shutil.copy(SRC/"start.py",root)
    for v,code in apps.items():
        f=root/"versions"/v[1:].replace("_","."); f.mkdir(parents=True); (f/"app.py").write_text("import pathlib,sys,time\nh=pathlib.Path(__file__).parent\nopen(h.parent.parent/'log','a').write(h.name+' ')\n"+code)
    return root
def go(root,t=20,kill=False):
    (root/"log").unlink(missing_ok=True); p=subprocess.Popen([sys.executable,root/"start.py"],start_new_session=True,stderr=subprocess.DEVNULL)
    if kill: time.sleep(1); os.killpg(p.pid,9); p.wait()
    else: p.wait(t); time.sleep(.3)
    return (root/"log").read_text().split()
OK="(h/'ok').write_text('')\n"; CRASH="raise SystemExit(3)"; SEG="import os;os.kill(os.getpid(),11)"; HANG="time.sleep(60)"
x=setup(v2_2=OK,v2_10=OK); assert go(x)==["2.10"]==go(x)
for bad in (CRASH,SEG,"import nothing_here"): x=setup(v2_2=OK,v2_3=bad); assert go(x)==["2.3","2.2"] and go(x)==["2.2"]
x=setup(v2_2=OK,v2_3=HANG); assert go(x,kill=True)==["2.3"]==go(x,kill=True) and go(x)==["2.2"]
x=setup(v2_3=CRASH); assert go(x)==["2.3"]==go(x); x=setup(v2_2=CRASH,v2_3=CRASH); assert go(x)==["2.3","2.2"] and go(x)==["2.2"]
x=setup(v2_2=OK,v2_3="sys.exit(0)"); assert [go(x) for _ in range(4)]==[["2.3"]]*4
x=setup(v2_2=OK,v2_3=OK+CRASH); assert go(x)==["2.3"]==go(x); print("start.py: newest, crash, hang, closed early: ok")
print("ALL OK")
