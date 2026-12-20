"""Build release archives with an explicit allowlist. No working database is packaged."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

root = Path(__file__).resolve().parent
image = root / "images" / "bootstrap"
graph = json.loads((image / "image.json").read_text())
source = {"image.json": image / "image.json"}
for node in graph["nodes"].values():
    for field in node["fields"]:
        if "file" in field:
            name = field["file"]
            if not (image / name).resolve().is_relative_to(image):
                raise ValueError(name)
            source[name] = image / name

dist = root / "dist"
dist.mkdir(exist_ok=True)
pyrsisto = root.parent / "pyrsisto-repo"
host = {name: root / name for name in ("Webjects.command", "LICENSE", "README.md", "BOOTSTRAP.md",
                                      "DESIGN.md", "examples/inspector.py", ".gitignore",
                                      ".gitattributes", "tests/test_desktop.py",
                                      "tests/test_images.py", "tests/browser.cjs")}
host["Pyrsisto-LICENSE"] = pyrsisto / "LICENSE"
for folder in (root / "webjects", pyrsisto / "pyrsisto"):
    for file in folder.glob("*.py"):
        host[folder.name + "/" + file.name] = file
host.update({"images/bootstrap/" + name: file for name, file in source.items()})


def archive(title, files):
    target = dist / (title + ".zip")
    with ZipFile(target, "w") as bundle:
        for name, path in sorted(files.items()):
            info = ZipInfo(title + "/" + name)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    return hashlib.sha256(target.read_bytes()).hexdigest() + "  " + target.name + "\n"


(dist / "SHA256SUMS").write_text(archive("Webjects-1.0", host) +
                                 archive("Bootstrap-Image-1.0", {**source, "LICENSE": root / "LICENSE"}))
