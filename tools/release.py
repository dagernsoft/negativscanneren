# SPDX-License-Identifier: GPL-3.0-or-later
"""Make the signed files of an update: release.py <app folder> <private key file> <out folder> "<what is new>" """
import base64
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key

app, key, out, news = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
code = (app / "updates.py").read_text(encoding="utf-8")
version = re.search(r'^VERSION = "([0-9.]+)"$', code, re.M)[1]
private = load_pem_private_key(key.read_bytes(), None)
public = base64.b64encode(private.public_key().public_bytes_raw()).decode()
assert public in code, "the app would refuse this key"
out.mkdir(parents=True, exist_ok=True)
file = out / f"oppdatering-{version}.zip"
with zipfile.ZipFile(file, "x", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(app.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.name not in {"ok", "bad", "tries"}:
            z.write(f, f.relative_to(app).as_posix())
data = file.read_bytes()
text = json.dumps({"app": "negativscanneren", "version": version, "size": len(data),
                   "sha256": hashlib.sha256(data).hexdigest(), "news": news}, ensure_ascii=False)
signature = base64.b64encode(private.sign(text.encode())).decode()
with open(out / "oppdatering.json", "x", encoding="utf-8") as f:
    json.dump({"update": text, "signature": signature}, f, ensure_ascii=False, indent=1)
print(version, len(data))
