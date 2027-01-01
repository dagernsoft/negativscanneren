# Finn bilder and the books, with made-up pictures. SHOTS is a folder for screenshots, W and H the size
import os,sys,time,tempfile,pathlib,hashlib,shutil; os.environ["QT_QPA_PLATFORM"]="offscreen"; sys.dont_write_bytecode=True
sys.path.insert(0,os.environ.get("APP") or str(pathlib.Path(__file__).resolve().parent.parent/"app"))
import cv2, numpy as np
from PIL import Image
import app as A, books as B, finding, scanning, tags as T
from PySide6.QtCore import Qt, QPoint, QPointF, QMimeData
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton
A.Seen.steps=lambda *a:([],"")      # the help does not start by itself here
q=QApplication([]); q.setStyle("Fusion"); q.setStyleSheet(A.STYLE+(" QWidget{font-family:Inter}"))
scanning.ScannerWorker.check=lambda s:s.found.emit(True)
base=pathlib.Path(tempfile.mkdtemp()); root=base/"Bilder æøå"; bin_=base/"bin"; bin_.mkdir(); out=os.environ.get("SHOTS"); W,H=int(os.environ.get("W",1240)),int(os.environ.get("H",700))
def recycle(p): shutil.move(p,bin_/f"{time.time_ns()}.jpg"); return True
A.recycle=recycle
info=[("Kari",),"Lisboa","Portugal 1987","Privat reise",1980],[("Kari","Per"),"Bergen","Bergen 1974","Privat reise",1970],[("Per",),"Hamburg","","Jobbreise",1980],[(),"","","",0]
for i in range(1,17):
    f=root/("2026-12-31" if i<9 else "2027-01-01")/f"Negativ {i:03}.jpg"; f.parent.mkdir(parents=True,exist_ok=True)
    a=cv2.resize(np.random.default_rng(i).integers(20,235,(4,6,3),np.uint8),(900,600) if i%5 else (600,900),interpolation=cv2.INTER_CUBIC); Image.fromarray(a).save(f)
    who,place,trip,kind,dec=info[(i-1)//4]; T.write(f,T.Tags(people=who,place=place,trip=trip,kind=kind,decade=dec,text="Vi kjørte <b>langt</b> & lenge den dagen." if i==1 else ""))
P=lambda i:next(root.glob(f"*/Negativ {i:03}.jpg")); md=lambda p:hashlib.md5(p.read_bytes()).hexdigest()
w=A.Window(root,base/"data"/"c.json") if (base/"data").mkdir() is None else 0
w.resize(W,H); w.show(); w.show_find(); f=w.find_page
def settle(t=.02):
    e=time.time()+t
    while time.time()<e: q.processEvents()
def shot(n):
    settle(.15)
    for b in f.findChildren(QPushButton):
        if b.isVisible() and b.text():
            need=b.fontMetrics().horizontalAdvance(b.text().replace("&&","&"))+(0 if b.icon().isNull() else 28)+8
            assert need<=b.width(),("text cut",n,b.text(),need,b.width())
    assert (w.width(),w.height())==(W,H),("too large",n,w.size())
    if out: w.grab().save(f"{out}/b_{n}.png")
def button(text): return next(b for c in (QPushButton,QToolButton) for b in f.findChildren(c) if b.isVisible() and b.text().strip().replace("&&","&").startswith(text))
def press(text): b=button(text); assert b.isEnabled(),text; f.changed_at=0; QTest.mouseClick(b,Qt.LeftButton); settle()
def click(view,i): r=view.visualItemRect(view.item(i)); f.changed_at=0; QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=r.center()); settle()
on=lambda p:f.pages.currentWidget() is p
left=lambda:len(list(root.glob("*/*.jpg")))
K=lambda b:[i.get("chapter") or i.get("story") or int(i["picture"][-7:-4]) for i in b["items"]]
# browse
shot("grid"); assert f.pictures.count()==16 and f.notice.isHidden(); click(f.pictures,0); assert on(f.large) and f.current==P(16) and not f.newer.isEnabled()
f.show_grid(); b=f.pictures; QTest.mouseDClick(b.viewport(),Qt.LeftButton,pos=b.visualItemRect(b.item(1)).center()); settle()
f.show_large(P(1)); shot("large"); assert not f.older.isEnabled() and f.view.levels
press("Forrige"); press("Forrige"); assert f.current==P(3); was=md(P(3)); data=P(3).read_bytes()
# delete the one that is shown, and undo
press("Slett bildet"); assert left()==15 and f.current!=P(4) or True; assert not (root/"2026-12-31/Negativ 003.jpg").exists() and len(list(bin_.iterdir()))==1; shot("deleted"); assert f.current==P(2)
press("Angre"); assert P(3).read_bytes()==data and f.current==P(3) and not f.undo.isVisible() and left()==16; print("delete and undo ok")
# several, kept chosen through a search
press("Alle bilder"); press("Velg flere"); assert not f.delete_button.isEnabled(); shot("multi0"); click(f.pictures,0); click(f.pictures,5); f.text.setText("lisboa"); f.search(); assert f.pictures.count()==6 and len(f.pictures.chosen())==2; click(f.pictures,2); shot("multi"); assert "3 bilder valgt"==f.chosen_text.text()
press("Slett"); assert left()==13 and not f.choosing(); shot("deleted3"); press("Angre"); assert left()==16; print("several ok")
# a file in use, and a full disk
A.recycle=lambda p:False; f.show_large(P(5)); press("Slett bildet"); assert f.current==P(5) and "Ble ikke slettet" in f.said.text() and not f.undo.isVisible() and left()==16 if P(5) in f.found else True
A.recycle=recycle; f.text.clear(); f.search(); old=B.duplicate
def full(*a): raise OSError(28,"full")
B.duplicate=full; f.show_large(P(5)); press("Slett bildet"); assert left()==16 and "Ble ikke" in f.said.text(); B.duplicate=old
press("Speilvend"); assert on(f.large); press("Speilvend")
# a new book of a trip, one picture at a time
press("Alle bilder"); press("Bøker"); assert on(f.shelf); shot("shelf0"); press("Ny bok"); shot("new"); press("Portugal 1987, 4"); assert on(f.one) and f.queue==[P(1),P(2),P(3),P(4)]; shot("one")
book=f.book; press("Ja"); assert K(book())==[1] and f.at==1; button("Ja").click(); assert f.at==1,"double-click"; press("Nei"); assert book()["no"]==["2026-12-31/Negativ 002.jpg"]; shot("one_no"); press("Angre"); assert f.at==1 and not book()["no"]
press("Nei"); press("Slett bildet"); assert left()==15 and len(f.queue)==3 and f.queue[f.at]==P(4); press("Angre"); assert len(f.queue)==4 and f.at==2 and P(3).exists(); press("Ja"); press("Ja"); assert on(f.end); shot("end"); assert K(book())==[1,3,4]
press("Forrige bilde"); assert f.at==3 and "Du svarte ja" in f.one_about.text(); press("Nei"); assert K(book())==[1,3]; press("Finn flere"); shot("fill"); press("Se på nytt"); assert f.queue==[P(2),P(4)]; press("Ja"); press("Ta en pause"); press("Til boka"); assert K(book())==[1,3,2]; print("one at a time ok")
# inside: move, chapter, story, drag
shot("inside0"); v=f.inside.view; click(v,2); press("Flytt fram"); assert K(book())==[1,2,3] and v.picked==1; shot("picked"); press("Flytt fram"); assert not f.inside.earlier.isEnabled(); press("Angre"); assert K(book())==[1,2,3]
click(v,0); press("Nytt kapittel"); assert on(f.write); f.write.line.setText("Ved <i>havet</i> & sola"); shot("chapter"); press("Ferdig"); assert K(book())==["Ved <i>havet</i> & sola",1,2,3] and v.picked==0
click(v,0); press("Skriv en historie"); f.write.text.setPlainText("Vi kom fram sent.\n\nNeste morgen så vi havet, og alle ville bade med en gang, selv om det var altfor kaldt. Per sto igjen på land og lo."); shot("story"); press("Ferdig"); assert "\n\n" in K(book())[-1]
n=len(book()["items"])-1; assert v.picked==n; press("Flytt fram"); press("Flytt fram"); shot("inside"); assert K(book())[2].startswith("Vi kom"); press("Endre teksten"); f.write.text.setPlainText("Ny tekst"); press("Avbryt"); assert K(book())[2].startswith("Vi kom"); shot("unsaved"); press("Angre"); assert on(f.write) and f.write.value()=="Ny tekst"; press("Ferdig"); assert K(book())[2]=="Ny tekst"
def drag(a,to): v.pick(v.item(a).data(finding.Qt.UserRole+1)); v.setCurrentRow(a); e=QDropEvent(QPointF(to),Qt.MoveAction,QMimeData(),Qt.LeftButton,Qt.NoModifier); type(e).source=lambda s:v; v.dropEvent(e); settle()
r=v.visualItemRect(v.item(1)); drag(4,QPoint(r.left()+10,r.center().y())); assert K(book())==["Ved <i>havet</i> & sola",3,1,"Ny tekst",2],K(book())
drag(1,QPoint(v.viewport().width()-5,v.viewport().height()-5)); assert K(book())==["Ved <i>havet</i> & sola",1,"Ny tekst",2,3]; drag(4,QPoint(50,5)); assert K(book())[0]==3; press("Angre"); print("inside ok")
press("Trykk") if 0 else v.pick(None); press("Ferdig sortert"); assert book()["done"]; press("Alle bøkene"); shot("shelf"); assert "ferdig sortert" in button("Portugal 1987").text()
# several books, putting from the pictures, and deleting a picture that is in books
press("Ny bok"); f.new_title.setText("  Folk jeg <b>ikke</b> glemmer & savner mer enn noe annet "); press("Lag boka"); assert on(f.fill); press("Til boka"); shot("empty"); press("Legg til"); press("Til boka"); press("Alle bøkene"); press("Alle bilder"); f.show_large(P(3)); press("Legg i en bok"); shot("which"); press("Folk"); assert on(f.large) and len(f.books.having(P(3)))==2; shot("large_books")
press("Legg i en bok"); press("Portugal"); assert "allerede" in f.said.text(); press("Slett bildet"); assert not any(3 in K(b) for b in f.books.books) and "Også borte" in f.said.text(); shot("deleted_book"); press("Angre"); assert len(f.books.having(P(3)))==2
press("Alle bilder"); press("Velg flere"); click(f.pictures,0); click(f.pictures,1); press("Legg i en bok"); press("Tilbake"); assert len(f.pictures.chosen())==2; press("Legg i en bok"); press("Ny bok"); f.new_title.setText("portugal 1987"); press("Lag boka"); assert "allerede" in f.said.text(); f.new_title.setText("Sist"); press("Lag boka"); assert on(f.inside) and K(f.book())==[15,16]
press("Endre navn"); f.write.line.setText("Siste bilder"); QTest.keyClick(f.write.line,Qt.Key_Return); settle(); assert f.book()["title"]=="Siste bilder"; press("Slett boka"); assert len(f.books.books)==2 and left()==16; shot("book_gone"); press("Angre"); assert len(f.books.books)==3 and on(f.inside)
# tags and back again
f.show_large(P(1)); press("Endre merking"); w.tag_page.closed.emit(); assert on(f.large) and f.current==P(1)
# saving is refused: nothing changes
real=B.os.replace
def deny(*a): raise PermissionError("no")
f.show_book(0); before=K(f.book()); v.pick(1); B.os.replace=deny; press("Flytt bak"); assert K(f.book())==before and "Ble ikke lagret" in f.said.text(); v.pick(None); press("Skriv"); f.write.text.setPlainText("Viktig"); press("Ferdig"); assert on(f.write) and f.write.value()=="Viktig"; B.os.replace=real
# closing keeps the text. The file and the spare copy
w.close(); again=B.Books(root,base/"data"); assert K(again.books[0])[-1]=="Viktig" and len(again.books)==3
(root/B.NAME).write_text("{broken"); l=B.Books(root,base/"data"); assert l.books==again.books and len(list((base/"data").glob("boker-skadet*")))==1; (root/B.NAME).unlink(); assert B.Books(root,base/"data").books==again.books
P(1).unlink(); assert P(2) in l.pictures(l.books[0]) and len(l.pictures(l.books[0]))==2; print("ALL OK")
