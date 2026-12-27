"""Build Kodi ZIPs and static Pages repository; standard library only."""
import hashlib
import html
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
ADDONS = ("repository.maktala", "plugin.video.maktala")

def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    catalogue = ET.Element("addons")
    links = []
    for name in ADDONS:
        source = ROOT / name
        addon = ET.parse(source / "addon.xml").getroot()
        assert addon.attrib["id"] == name
        version = addon.attrib["version"]
        catalogue.append(addon)
        folder = OUT / name
        folder.mkdir()
        target = folder / f"{name}-{version}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(source.rglob("*")):
                if path.is_file() and not any(p.startswith(".") or p == "__pycache__" for p in path.relative_to(source).parts) and path.suffix != ".pyc":
                    z.write(path, path.relative_to(ROOT))
        # Kodi's file manager browses HTML directory listings, so expose each ZIP.
        (folder / "index.html").write_text(f'<!doctype html><meta charset="utf-8"><a href="../">Parent directory</a><br><a href="{target.name}">{target.name}</a>\n', encoding="utf-8")
        links.append(f'<a href="{name}/">{name}/</a><br><a href="{name}/{target.name}">{target.name}</a><br>')
        for asset in ("icon.png", "fanart.jpg"):
            if (source / asset).exists():
                shutil.copyfile(source / asset, folder / asset)
    ET.indent(catalogue)
    xml = ET.tostring(catalogue, encoding="utf-8", xml_declaration=True)
    (OUT / "addons.xml").write_bytes(xml)
    (OUT / "addons.xml.md5").write_text(hashlib.md5(xml).hexdigest(), encoding="ascii")
    (OUT / ".nojekyll").touch()
    (OUT / "index.html").write_text('<!doctype html><html><head><meta charset="utf-8"><title>Maktala Repository</title></head><body><h1>Maktala Repository</h1>' + "".join(links) + '</body></html>', encoding="utf-8")
    print("Built", OUT)

if __name__ == "__main__":
    build()
