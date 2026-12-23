"""Build release archives with an explicit allowlist. No working database is packaged."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

root = Path(__file__).resolve().parent
def image_source(image):
    graph = json.loads((image / "image.json").read_text())
    source = {"image.json": image / "image.json"}
    for node in graph["nodes"].values():
        for field in node["fields"]:
            if "file" in field:
                name = field["file"]
                if not (image / name).resolve().is_relative_to(image.resolve()):
                    raise ValueError(name)
                source[name] = image / name
    return source


dist = root / "dist"
dist.mkdir(exist_ok=True)
pyrsisto = root.parent / "pyrsisto-repo"
host = {name: root / name for name in ("Webjects Images.command", "Webjects.command", "requirements.txt", "requirements-ldap.txt", "catalogue.json", "LICENSE", "README.md", "BOOTSTRAP.md",
                                      "DESIGN.md", "COURSE.md", "COURSE-ADMIN.md", "DISCUSSIONS.md", "REQUESTS.md", "ADMINISTRATION.md", "examples/inspector.py", ".gitignore",
                                      ".gitattributes", "tests/test_desktop.py",
                                      "tests/test_inspector.py", "tests/test_website.py", "tests/test_directory.py", "tests/test_administration.py", "tests/browser_ldap.cjs", "tests/check_gateway.py", "tests/test_library.py", "tests/test_bundles.py", "tests/test_security.py", "tests/test_images.py", "tests/browser.cjs")}
host["deployment/supervisor.py"] = root / "deployment/supervisor.py"
host["Pyrsisto-LICENSE"] = pyrsisto / "LICENSE"
for asset in ("course.html", "developer.js", "course.js", "course.css", "highlight.vim", "webjects-python.vim", "library.html", "library.css", "library.js", "export.html", "activate.html", "manager.html", "manager.css", "launch.html", "setup.html", "login.html", "login.css", "login.js"):
    host["webjects/" + asset] = root / "webjects" / asset
for folder in (root / "webjects", pyrsisto / "pyrsisto"):
    for file in folder.glob("*.py"):
        host[folder.name + "/" + file.name] = file
def build_academic(parent, child):
    """Materialize a complete standalone image from the parent and course additions."""
    base = root / parent["source"]
    output = root / child["source"]
    overlay = root / "forks" / child.get("overlay", child["id"])
    if not output.resolve().is_relative_to((root / "images").resolve()) or output.resolve()==base.resolve():
        raise ValueError("Unsafe fork destination")
    for name, source in image_source(base).items():
        file = output / name
        if not file.resolve().is_relative_to(output.resolve()):
            raise ValueError("Invalid fork file")
        contents = source.read_bytes()
        if name=="image.json" and child.get("welcomeHeading"):
            graph = json.loads(contents)
            page, = (obj for obj in graph["nodes"].values() if (obj.get("owner") or [None])[-1]=="welcomePage")
            heading, = (field for field in page["fields"] if field["key"]=="heading")
            heading["value"] = child["welcomeHeading"]
            overrides = root / "forks" / child.get("contentSource", child["id"])
            if overrides.is_dir():
                for override in overrides.glob("*.json"):
                    obj, = (node for node in graph["nodes"].values() if node.get("owner")==[page["owner"][0],override.stem])
                    fields = json.loads(override.read_text())
                    if set(fields) != {f["key"] for f in obj["fields"]}:
                        raise ValueError("Check starter content overrides")
                    for field in obj["fields"]:
                        field["value"] = fields[field["key"]]
            for key, source, ref in (
                ("discussionGuide","academic-005","aaa56518a23d4ec3872be735c240f000"),
                ("requestGuide","academic-006","bad210046a9e46eda178b97162df5beb")):
                if not child.get(key):
                    continue
                guide = json.loads((root/"forks"/source/(key+".json")).read_text())
                app = page["owner"][0]
                graph["nodes"][app]["fields"].append(dict(key=key,value=dict(kind="object",ref=ref)))
                graph["nodes"][ref] = dict(body={},owner=[app,key],
                    fields=[dict(key=k,value=v) for k,v in guide.items()])
            contents = (json.dumps(graph,indent=2,sort_keys=True)+"\n").encode()
        elif name=="index.html":
            html = contents.decode()
            for marker, replacement in (
                ('class="image">'+parent["id"]+'<','class="image">'+child["id"]+'<'),
                ('<button id="site-open">','<button id="course-open">Course</button>\n<button id="site-open">'),
                ('</body>',(overlay/"course.html").read_text()+'</body>')):
                if html.count(marker)!=1:
                    raise ValueError("Review the course integration after the parent layout changed")
                html = html.replace(marker,replacement)
            if child.get("discussionGuide"):
                html = html.replace('<button id="site-open">','<button data-content="discussionGuide" data-fields="heading message">Discussion guide</button>\n<button id="site-open">')
            if child.get("requestGuide"):
                html = html.replace('<button id="site-open">','<button data-content="requestGuide" data-fields="heading message">Request guide</button>\n<button id="site-open">')
            contents = html.encode()
        elif name in ("desktop.js","style.css"):
            contents += b"\n" + (overlay/("course"+source.suffix)).read_bytes()
        file.parent.mkdir(parents=True,exist_ok=True)
        if not file.is_file() or file.read_bytes()!=contents:
            file.write_bytes(contents)


entries = {entry["id"]:entry for entry in json.loads((root / "catalogue.json").read_text())["images"]}
for child in entries.values():
    if child.get("fork"):
        build_academic(entries[child["parent"]],child)
starters = {}
for entry in entries.values():
    source = root / entry["source"]
    if not source.resolve().is_relative_to((root / "images").resolve()):
        raise ValueError("Invalid starter location")
    files = image_source(source)
    host.update({entry["source"] + "/" + name: file for name, file in files.items()})
    starters[entry["id"]] = files


def archive(title, files):
    target = dist / (title + ".zip")
    with ZipFile(target, "w") as bundle:
        for name, path in sorted(files.items()):
            info = ZipInfo(title + "/" + name)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    return hashlib.sha256(target.read_bytes()).hexdigest() + "  " + target.name + "\n"


parser = argparse.ArgumentParser()
parser.add_argument("--recipient", action="store_true", help="build the recipient runtime and starter images")
if parser.parse_args().recipient:
    (dist / "Webjects-Recipient.sha256").write_text(archive("Webjects-Recipient", host))
    server_files = {"webjects/" + name for name in (
        "__init__.py", "welcome.py", "developer.py", "administration.py", "desktop_worker.py", "developer.js", "runtime.py",
        "bundles.py", "portable.py", "image.py", "security.py", "auth.py",
        "highlight.py", "highlight.vim", "webjects-python.vim", "directory.py", "classlist.py", "discussions.py", "consideration.py", "course.py", "course.html", "course.js", "course.css",
        "website.py", "transport.py")}
    server_files.update(("requirements.txt", "requirements-ldap.txt", "LICENSE", "Pyrsisto-LICENSE", "COURSE.md", "COURSE-ADMIN.md", "DISCUSSIONS.md", "REQUESTS.md", "ADMINISTRATION.md"))
    server = {key: value for key, value in host.items() if key in server_files or key.startswith(("pyrsisto/", "images/academic-006/"))}
    (dist / "Webjects-Server.sha256").write_text(archive("Webjects-Server", server))
    for name in starters.keys() - {"boot-000"}:
        (dist / (name + ".sha256")).write_text(archive(name, {**starters[name], "LICENSE": root / "LICENSE"}))
else:
    (dist / "SHA256SUMS").write_text(archive("Webjects-1.0", host) +
                                     archive("Bootstrap-Image-1.0", {**starters["boot-000"], "LICENSE": root / "LICENSE"}))
