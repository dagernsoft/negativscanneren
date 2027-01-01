"""Copy only what the app needs into a new, empty folder. Deletes nothing."""
import shutil
from pathlib import Path
src, dst = Path("/tmp/build/Negativscanneren"), Path("/tmp/build/stage22")
dst.mkdir()   # fails if it already exists
KEEP_DLL = {"Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll"}
KEEP_PYD = {"QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd"}
qt = Path("python/Lib/site-packages/PySide6")
def wanted(rel):
    if "__pycache__" in rel.parts: return False
    if qt not in rel.parents: return True
    r = rel.relative_to(qt)
    if len(r.parts) == 1:
        if r.suffix == ".dll": return not r.name.startswith("Qt") and r.name != "opengl32sw.dll" or r.name in KEEP_DLL
        if r.suffix == ".pyd": return r.name in KEEP_PYD
        return r.suffix == ".py"
    return r.parts[0] == "plugins" and r.parts[1] in {"platforms", "styles", "imageformats"} and r.name not in {"qsvg.dll", "qpdf.dll"}
for f in src.rglob("*"):
    rel = f.relative_to(src)
    if f.is_file() and wanted(rel):
        (dst / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, dst / rel)
