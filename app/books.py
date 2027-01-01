# SPDX-License-Identifier: GPL-3.0-or-later
"""The books he sorts pictures into, and deleting pictures in a way that can be undone.

A book is a list of pictures, chapters and stories in his own order. The pictures stay where
they are, so a picture can be in several books, and taking it out of a book never deletes it.
"""
import copy
import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger("negativscanneren")
NAME = "Bøker.json"


def duplicate(source, target):
    """Copy a file, with the time it was changed."""
    target.write_bytes(source.read_bytes())
    stat = source.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))


class Books:
    """Kept in a file beside the pictures, so that the books follow the picture folder to another PC.

    There is a second copy with the settings of the app, for when the first one is damaged or gone.
    Each book is {"title", "done", "items", "no"}. Each item has one of "picture", "chapter" and "story",
    and "no" is the pictures he has looked at and did not want in this book.
    """

    def __init__(self, root, data):
        self.root = Path(root)
        self.file, self.spare = self.root / NAME, Path(data) / "boker.json"
        self.books = []
        self.load()

    def load(self):
        for file in (self.file, self.spare):
            try:
                self.books = self._read(file)
                return
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                log.exception("Could not read %s", file.name)
                try:        # keep it, since it will be written again
                    duplicate(file, self.spare.with_name(f"boker-skadet-{time.time():.0f}.json"))
                except OSError:
                    log.exception("Could not keep a copy")
        self.books = []

    @staticmethod
    def _read(file):
        books = []
        for b in json.loads(file.read_text("utf-8"))["books"]:
            items = [{k: str(i[k])} for i in b["items"] for k in ("picture", "chapter", "story") if k in i]
            books.append({"title": str(b["title"]), "done": bool(b.get("done")), "items": items,
                          "no": [str(n) for n in b.get("no", [])]})
        return books

    def change(self, how):
        """Run how(), and save. If that fails, nothing is changed. Returns True if it worked."""
        before = copy.deepcopy(self.books)
        how()
        text = json.dumps({"version": 1, "books": self.books}, ensure_ascii=False, indent=1)
        try:
            self._write(self.file, text)
        except OSError:
            log.exception("Could not save the books")
            self.books = before
            return False
        try:
            self._write(self.spare, text)
        except OSError:
            log.exception("Could not save the spare copy of the books")
        return True

    @staticmethod
    def _write(file, text):
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".tmp")
        try:
            with open(temp, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, file)
        except OSError:
            temp.unlink(missing_ok=True)
            raise

    def restore(self, books):
        """Go back to an earlier copy of all the books."""
        return self.change(lambda: self.books.__setitem__(slice(None), copy.deepcopy(books)))

    def copy(self):
        return copy.deepcopy(self.books)

    # ---- pictures ----
    def key(self, path):
        return Path(path).relative_to(self.root).as_posix()

    def path(self, item):
        return self.root / item["picture"]

    def pictures(self, book):
        """The pictures in a book that still exist, in order."""
        return [p for i in book["items"] if "picture" in i and (p := self.path(i)).is_file()]

    def having(self, path):
        """The books that a picture is in."""
        item = {"picture": self.key(path)}
        return [b for b in self.books if item in b["items"]]

    # These change a book. Call them through change().
    def put(self, book, paths):
        for path in paths:
            item = {"picture": self.key(path)}
            if item not in book["items"]:
                book["items"].append(item)
            if item["picture"] in book["no"]:
                book["no"].remove(item["picture"])

    def say_no(self, book, path):
        name = self.key(path)
        book["items"] = [i for i in book["items"] if i.get("picture") != name]
        if name not in book["no"]:
            book["no"].append(name)

    def take_out(self, paths):
        """Forget pictures that are deleted. A new scan can get the same name."""
        gone = {self.key(p) for p in paths}
        for b in self.books:
            b["items"] = [i for i in b["items"] if i.get("picture") not in gone]
            b["no"] = [n for n in b["no"] if n not in gone]


class Bin:
    """Deletes pictures to the recycle bin, and can bring the latest ones back.

    Windows does not tell for certain where a file in the recycle bin is. So the pictures are
    copied to a folder of the app first, and stay there until the next time something is deleted.
    """

    def __init__(self, recycle, folder):
        self.recycle, self.folder = recycle, Path(folder)
        self.kept = []          # (copy, where it was)

    def delete(self, paths):
        """Returns the ones that were deleted."""
        self.clear()
        for n, path in enumerate(paths):
            copied = self.folder / f"{n}.jpg"
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                duplicate(path, copied)
                moved = self.recycle(path) or not path.exists()
            except OSError:
                log.exception("Could not delete %s", path.name)
                moved = False
            if moved:
                self.kept.append((copied, path))
            else:
                copied.unlink(missing_ok=True)
        return [path for _, path in self.kept]

    def undo(self):
        """Bring them back. Returns True if all of them are back."""
        left = []
        for copied, path in self.kept:
            try:
                if path.exists():
                    raise FileExistsError(path.name)
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                duplicate(copied, temp)
                os.replace(temp, path)
                copied.unlink(missing_ok=True)
            except OSError:
                log.exception("Could not bring back %s", path.name)
                left.append((copied, path))
        self.kept = left
        return not left

    def clear(self):
        """Remove the copies. The pictures are still in the recycle bin."""
        self.kept = []
        for file in self.folder.glob("*.jpg"):
            try:
                file.unlink()
            except OSError:
                log.exception("Could not remove a copy")
