# draws the Lucide icons as png files for the app
import os; os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtGui import *; from PySide6.QtCore import *; from PySide6.QtSvg import QSvgRenderer
a=QGuiApplication([]); D="/tmp/icons/x/package/icons/"; O="/tmp/build/Negativscanneren/app/icons/"
names=dict(film="film",slide="image",picture="image",search="search",lighter="sun",darker="moon",rotate="rotate-cw",mirror="flip-vertical-2",undo="undo-2",discard="trash-2",eye="eye",fit="zoom-out",done="check",back="arrow-left",cancel="x",tag="tag",folder="folder-open",all="check-check",down="chevron-down",book="book-open",plus="plus",pen="pencil",forward="arrow-right",minus="minus",help="circle-question-mark")
def draw(n,svg,c):
    r=QSvgRenderer(QByteArray(open(D+svg+".svg").read().replace("currentColor",c).replace('stroke-width="2"','stroke-width="1.75"').encode())); i=QImage(96,96,QImage.Format_ARGB32); i.fill(0); p=QPainter(i); r.render(p); p.end(); i.save(O+n+".png")
for n,s in names.items(): draw(n,s,"#1a1a1a")
for n in ("cancel","done","book","picture"): draw(n+"-white",names[n],"#ffffff")
