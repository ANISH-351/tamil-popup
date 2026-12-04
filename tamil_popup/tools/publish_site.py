"""Copy the freshly built exe into the website and fill in version / size / SHA-256.

Run after build.bat:  python tools/publish_site.py [path/to/TamilPopup.exe]
Reads   ../site/index.template.html and ../site/site.json
Writes  ../public/index.html, ../public/downloads/TamilPopup.exe, ../public/downloads/SHA256SUMS.txt
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent  # tamil_popup/
ROOT = APP.parent  # repository root
SITE = ROOT / "site"
PUBLIC = ROOT / "public"
EXE = APP / "dist" / "TamilPopup.exe"


def main() -> None:
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else EXE
    if not exe.exists():
        raise SystemExit(f"{exe} not found - run build.bat first")
    meta = json.loads((SITE / "site.json").read_text(encoding="utf-8"))

    downloads = PUBLIC / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    target = downloads / "TamilPopup.exe"
    shutil.copy2(exe, target)

    sha256 = hashlib.sha256(target.read_bytes()).hexdigest()
    size_mb = f"{target.stat().st_size / 1_000_000:.0f}"
    (downloads / "SHA256SUMS.txt").write_text(f"{sha256}  TamilPopup.exe\n", encoding="utf-8")

    html = (SITE / "index.template.html").read_text(encoding="utf-8")
    values = {
        "{{VERSION}}": meta["version"],
        "{{SIZE_MB}}": size_mb,
        "{{SHA256}}": sha256,
        "{{REPO_URL}}": meta["repo_url"],
    }
    for key, value in values.items():
        html = html.replace(key, value)
    if "{{" in html:
        raise SystemExit("Unfilled placeholder left in the template")
    (PUBLIC / "index.html").write_text(html, encoding="utf-8")
    print(f"site updated: v{meta['version']}, {size_mb} MB, sha256 {sha256}")


if __name__ == "__main__":
    main()
