# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads and writes the tags stored inside each picture, and finds pictures by tag.

The tags are kept in the JPEG header (XMP and Exif), so they follow the picture
when it is copied. The picture itself is never compressed again.
"""
import io
import json
import logging
import os
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageOps

log = logging.getLogger("negativscanneren")
KINDS = ("Jobbreise", "Privat reise", "Familie")
PARTS = {"": (0, 9), "Tidlig": (0, 3), "Midt i": (4, 6), "Sent": (7, 9)}

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DC = "http://purl.org/dc/elements/1.1/"
OWN = "urn:negativscanneren:1.0"
for prefix, uri in (("x", "adobe:ns:meta/"), ("rdf", RDF), ("dc", DC), ("nsk", OWN)):
    ET.register_namespace(prefix, uri)
XMP_HEAD = b"http://ns.adobe.com/xap/1.0/\0"
EXIF_HEAD = b"Exif\0\0"
XP_KEYWORDS = 0x9C9E    # the "Tags" field in Windows
XP_TITLE = 0x9C9B       # the "Title" field in Windows
TEXT_LENGTH = 400


@dataclass(frozen=True)
class Tags:
    kind: str = ""
    place: str = ""
    company: str = ""
    keywords: tuple = ()
    decade: int = 0         # such as 1970, or 0 when unknown
    part: str = ""          # "", "Tidlig", "Midt i" or "Sent"
    people: tuple = ()
    trip: str = ""          # the name of a trip
    year: int = 0           # the exact year, when it is known. decade is set too
    text: str = ""          # a few words about the picture

    def period(self):
        if self.year:
            return str(self.year)
        if not self.decade:
            return ""
        if not self.part:
            return f"{self.decade}-årene"
        first, last = PARTS[self.part]
        return f"ca. {self.decade + first}–{self.decade + last}"

    def words(self):
        """All the tags as plain words, the way other programs show them."""
        found = [self.kind, *self.people, self.place, self.trip, self.company, *self.keywords, self.period()]
        return list(dict.fromkeys(w for w in found if w))


def tidy(text):
    """Remove extra spaces, and the signs that separate tags."""
    for sign in ";,":
        text = text.replace(sign, " ")
    text = "".join(c for c in text if c.isprintable())
    return " ".join(text.split())[:60]


def tidy_text(text):
    """A few sentences on one line, with the signs that they need."""
    return "".join(c for c in " ".join(text.split()) if c.isprintable())[:TEXT_LENGTH]


# ---- the JPEG header ----
def _segments(data):
    """Return the header segments [(marker, content)] and where the rest starts."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG file")
    found, pos = [], 2
    while data[pos] == 0xFF and data[pos + 1] != 0xDA:
        size = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
        found.append((data[pos + 1], data[pos + 4 : pos + 2 + size]))
        pos += 2 + size
    return found, pos


def _description(xmp):
    """Parse the XMP text, or start a new one. Returns (whole tree, description)."""
    root = None
    if xmp:
        try:
            root = ET.fromstring(xmp[xmp.index(b"<") : xmp.rindex(b">") + 1].split(b"<?xpacket end")[0])
        except (ET.ParseError, ValueError):
            log.warning("Unreadable tags were replaced")
    if root is None or root.find(f".//{{{RDF}}}RDF") is None:
        root = ET.Element("{adobe:ns:meta/}xmpmeta")
        ET.SubElement(root, f"{{{RDF}}}RDF")
    rdf = root.find(f".//{{{RDF}}}RDF")
    if rdf.find(f"{{{RDF}}}Description") is None:
        ET.SubElement(rdf, f"{{{RDF}}}Description", {f"{{{RDF}}}about": ""})
    return root, rdf


def read(path):
    """Read the tags of one picture. Only the start of the file is read."""
    with open(path, "rb") as f:
        data = f.read(200_000)
    try:
        segments, _ = _segments(data)
    except (ValueError, IndexError, struct.error):
        return Tags()
    xmp = next((c for m, c in segments if m == 0xE1 and c.startswith(XMP_HEAD)), None)
    if not xmp:
        return Tags()
    _, rdf = _description(xmp[len(XMP_HEAD):])
    own = {}
    for d in rdf.findall(f"{{{RDF}}}Description"):
        for name in ("kind", "place", "company", "keywords", "decade", "part", "people", "trip", "year", "text"):
            key = f"{{{OWN}}}{name}"
            value = d.get(key) or d.findtext(key)
            if value:
                own[name] = value
    decade = own.get("decade", "")
    part = own.get("part", "")
    year = own.get("year", "")
    return Tags(own.get("kind", ""), own.get("place", ""), own.get("company", ""),
                tuple(k for k in own.get("keywords", "").split(";") if k),
                int(decade) if decade.isdigit() else 0, part if part in PARTS else "",
                tuple(k for k in own.get("people", "").split(";") if k), own.get("trip", ""),
                int(year) if year.isdigit() else 0, own.get("text", ""))


def write(path, tags):
    """Replace the tags in one picture. Everything else in the file is kept."""
    path = Path(path)
    data = path.read_bytes()
    segments, rest = _segments(data)
    old = read(path)
    old_words = set(old.words())

    xmp = next((c[len(XMP_HEAD):] for m, c in segments if m == 0xE1 and c.startswith(XMP_HEAD)), None)
    root, rdf = _description(xmp)
    others = []     # tags that another program has added
    for d in rdf.findall(f"{{{RDF}}}Description"):
        for key in [k for k in d.keys() if k.startswith(f"{{{OWN}}}")]:
            del d.attrib[key]
        for child in list(d):
            if child.tag == f"{{{DC}}}subject":
                others += [li.text for li in child.iter(f"{{{RDF}}}li") if li.text and li.text not in old_words]
                d.remove(child)
            elif child.tag.startswith(f"{{{OWN}}}"):
                d.remove(child)
    words = list(dict.fromkeys(tags.words() + others))
    d = rdf.find(f"{{{RDF}}}Description")
    if words:
        bag = ET.SubElement(ET.SubElement(d, f"{{{DC}}}subject"), f"{{{RDF}}}Bag")
        for word in words:
            ET.SubElement(bag, f"{{{RDF}}}li").text = word
    own = {"kind": tags.kind, "place": tags.place, "company": tags.company,
           "keywords": ";".join(tags.keywords), "decade": str(tags.decade or ""), "part": tags.part,
           "people": ";".join(tags.people), "trip": tags.trip, "year": str(tags.year or ""), "text": tags.text}
    for name, value in own.items():
        if value:
            ET.SubElement(d, f"{{{OWN}}}{name}").text = value
    new_xmp = (XMP_HEAD + '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'.encode()
               + ET.tostring(root, encoding="utf-8") + b'<?xpacket end="w"?>')

    with Image.open(path) as image:
        exif = image.getexif()
        exif[XP_KEYWORDS] = (";".join(words) + "\0").encode("utf-16-le")
        if tags.text:
            exif[XP_TITLE] = (tags.text + "\0").encode("utf-16-le")
        elif old.text and XP_TITLE in exif:
            del exif[XP_TITLE]
        new_exif = exif.tobytes()
    if not new_exif.startswith(EXIF_HEAD):
        new_exif = EXIF_HEAD + new_exif
    if max(len(new_xmp), len(new_exif)) > 65000:
        raise ValueError("too many tags")

    kept = [(m, c) for m, c in segments if not (m == 0xE1 and c.startswith((XMP_HEAD, EXIF_HEAD)))]
    at = 1 if kept and kept[0][0] == 0xE0 else 0
    kept[at:at] = [(0xE1, new_exif), (0xE1, new_xmp)]
    _replace(path, kept, data[rest:])


def mirror(path):
    """Mirror a saved picture, and keep its tags."""
    path = Path(path)
    kept = [(m, c) for m, c in _segments(path.read_bytes())[0] if m == 0xE1]
    new = io.BytesIO()
    with Image.open(path) as image:
        ImageOps.mirror(image).save(new, "JPEG", quality=95, subsampling=0, dpi=image.info.get("dpi", (0, 0)))
    segments, rest = _segments(new.getvalue())
    segments = [(m, c) for m, c in segments if m != 0xE1]
    segments[1:1] = kept
    _replace(path, segments, new.getvalue()[rest:])


def _replace(path, segments, rest):
    """Write the new file completely before it takes the place of the old one."""
    head = b"".join(struct.pack(">BBH", 0xFF, m, len(c) + 2) + c for m, c in segments)
    temp = path.with_suffix(".tmp")
    try:
        temp.write_bytes(b"\xff\xd8" + head + rest)
        os.replace(temp, path)
    except OSError:
        temp.unlink(missing_ok=True)    # the picture is unchanged
        raise


# ---- finding pictures ----
class Library:
    """Knows the tags of every picture in the picture folder.

    The files are always right. The cache only saves reading them all again.
    """

    def __init__(self, root, cache):
        self.root, self.cache = Path(root), Path(cache)
        self.known = {}         # path -> (time changed, size, Tags)
        try:
            for name, (time, size, values) in json.loads(self.cache.read_text("utf-8")).items():
                for field in ("keywords", "people"):
                    values[field] = tuple(values[field])
                self.known[name] = (time, size, Tags(**values))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.known = {}

    def refresh(self):
        now = {}
        for path in self.root.glob("*/*.jpg"):
            try:
                stat = path.stat()
                old = self.known.get(str(path))
                if old and old[:2] == (stat.st_mtime, stat.st_size):
                    now[str(path)] = old
                else:
                    now[str(path)] = (stat.st_mtime, stat.st_size, read(path))
            except OSError:
                log.exception("Could not read %s", path.name)
        if now != self.known:
            self.known = now
            try:
                self.cache.write_text(json.dumps(
                    {p: (t, s, vars(tags)) for p, (t, s, tags) in now.items()}), "utf-8")
            except OSError:
                log.exception("Could not write the cache")

    def tags(self, path):
        entry = self.known.get(str(path))
        return entry[2] if entry else read(path)

    def used(self, field):
        """Values used before for a field such as place or people, the latest first."""
        found = {}
        for _, _, tags in sorted(self.known.values(), key=lambda e: e[0], reverse=True):
            value = getattr(tags, field)
            for word in value if isinstance(value, tuple) else (value,):
                if word:
                    found.setdefault(word.casefold(), word)
        return list(found.values())

    def spelling(self, field, text):
        """Use the spelling from before, so "bergen" and "Bergen" become one tag."""
        text = tidy(text)
        return next((w for w in self.used(field) if w.casefold() == text.casefold()), text)

    def find(self, text="", kind="", decade=None):
        """Pictures that match everything, newest first. decade 0 means unknown."""
        wanted = text.casefold().split()
        found = []
        for name, (_, _, tags) in self.known.items():
            path = Path(name)
            where = " ".join([*tags.words(), tags.text, path.stem, path.parent.name]).casefold()
            if (all(w in where for w in wanted) and (not kind or tags.kind == kind)
                    and (decade is None or tags.decade == decade)):
                found.append(path)
        return sorted(found, key=lambda p: (p.parent.name, p.name), reverse=True)

    def update(self, paths, **changes):
        """Change some of the tags on several pictures. Returns the ones that failed."""
        failed = []
        for path in paths:
            try:
                write(path, replace(read(path), **changes))
            except (OSError, ValueError):
                log.exception("Could not tag %s", Path(path).name)
                failed.append(path)
        self.refresh()
        return failed
