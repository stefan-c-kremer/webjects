"""Webjects text image v1. Read and write data, never execute SQL or Python from a file."""
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from . import Storage, _Dict
from .image import approvals, write_json
from pyrsisto.methods import BoundMethod

FORMAT = "webjects-image-1"
ASSETS = {"html": "index.html", "css": "style.css", "script": "desktop.js"}
PIN = "5d27029389a77274edb86128eb69befdf9a64f90"


def _encode(slot):
    return {"blob": slot.hex()} if isinstance(slot, bytes) else slot


def _decode(slot):
    if type(slot) in (str, int):
        return slot
    return bytes.fromhex(slot["blob"])


def _check(db):
    sql = db._db
    db.check_integrity()
    if sql.execute("pragma user_version").fetchone()[0] != 3:
        raise ValueError("Only a v3 local development database is supported")
    tables = {r[0] for r in sql.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables != {"pyrsist_nodes", "entries", "refs", "credentials", "members", "grants"}:
        raise ValueError("Service metadata or unexpected tables in development image")
    for table in ("credentials", "members", "grants"):
        if sql.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            raise ValueError("Remove service data from a separate development copy first")
    rows = sql.execute("SELECT child, parent, slot FROM refs WHERE owning=1")
    parents = {child: (parent, slot) for child, parent, slot in rows}
    # Detached nodes and disconnected cycles must not leak into a public image.
    paths = {"root": ""}
    for node, in sql.execute("SELECT id FROM pyrsist_nodes ORDER BY id"):
        if node != "root" and not re.fullmatch("[a-f0-9]{32}", node):
            raise ValueError("Invalid object ID")
        current, stack = node, []
        while current not in paths:
            if current in stack or current not in parents:
                raise ValueError("Detached object or ownership cycle in image")
            stack.append(current)
            current = parents[current][0]
        for child in reversed(stack):
            parent, slot = parents[child]
            paths[child] = (paths[parent] + "." + str(slot)).lstrip(".")
    if "root" in parents:
        raise ValueError("Root cannot be owned")
    if db.format_version != 1 or not {"system", "browser", "desktop"} <= set(db):
        raise ValueError("Unsupported desktop format")
    return parents, paths


def _files(db, include_workspace):
    parents, paths = _check(db)
    sql = db._db
    files = {}
    names = set()
    nodes = {}
    pins = set()
    for node, body in sql.execute("SELECT id, body FROM pyrsist_nodes ORDER BY id"):
        fields = []
        record = nodes[node] = {"body": json.loads(body), "fields": fields}
        if node in parents:
            parent, slot = parents[node]
            record["owner"] = [parent, _encode(slot)]
        rows = sql.execute("SELECT key,value FROM entries WHERE node=? ORDER BY rowid", (node,))
        for key, raw in rows:
            value = json.loads(raw)
            field = {"key": _encode(key)}
            if isinstance(value, dict) and "method" in value:
                source = value["method"]
                bound = BoundMethod(db, _Dict(db, node), key, source)
                pins.add(bound.digest)
                label = paths[node] + "." + key
                if not re.fullmatch(r"[A-Za-z0-9_.]{1,180}", label) or label.startswith("."):
                    label = node + "-" + key.encode().hex()
                filename = f"methods/{label}.py"
                if filename.casefold() in names:
                    raise ValueError(f"Conflicting method filenames: {filename}")
                names.add(filename.casefold())
                field["file"] = filename
                files[filename] = source
            elif paths[node] == "browser" and key in ASSETS:
                field["file"] = ASSETS[key]
                files[ASSETS[key]] = value
            else:
                if not include_workspace and key == "value":
                    if paths[node] == "desktop.workspace.editor":
                        value = db.system.starter
                    elif paths[node] == "desktop.workspace.output":
                        value = "Ready."
                field["value"] = value
            fields.append(field)
    if not set(ASSETS.values()) <= files.keys():
        raise ValueError("Missing browser assets")
    if not pins <= db._trusted_methods:
        raise PermissionError("Image contains methods without local approval")
    graph = {"format": FORMAT, "pyrsisto_commit": PIN, "nodes": nodes}
    files["image.json"] = json.dumps(graph, indent=2, sort_keys=True, allow_nan=False) + "\n"
    for name, contents in files.items():
        if not isinstance(contents, str):
            raise ValueError(f"Expected text for {name}")
    return files


def export_image(path, target, *, include_workspace=False, update=False):
    """Export one committed snapshot. Update only an existing image-only directory."""
    pins = json.loads(approvals(path).read_text())
    with Storage(path, readonly=True, trusted_methods=pins) as db, db._readonly_transaction():
        from .security import claimed, strip_accounts
        if claimed(db):
            with Storage(trusted_methods=pins) as snapshot:
                db._db.backup(snapshot._db)
                with snapshot.transaction():
                    strip_accounts(snapshot)
                    files = _files(snapshot, include_workspace)
        else:
            files = _files(db, include_workspace)
    if target.is_symlink() or target.resolve() in path.resolve().parents:
        raise ValueError("Use a separate image directory")
    if target.exists():
        if not update:
            raise FileExistsError(target)
        if (not (target / "image.json").is_file() or
                json.loads((target / "image.json").read_text()).get("format") != FORMAT):
            raise ValueError("Refusing to replace a non-image directory")
        graph = json.loads((target / "image.json").read_text())
        owned = {f["file"] for record in graph["nodes"].values()
                 for f in record["fields"] if "file" in f}
        for part in target.rglob("*"):
            rel = part.relative_to(target).as_posix()
            if part.is_symlink() or (part.is_dir() and rel != "methods") or (
                    rel not in {"image.json", "methods"} and rel not in owned):
                raise ValueError(f"Unexpected file in image directory: {rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "image"
        (stage / "methods").mkdir(parents=True)
        for filename, contents in files.items():
            (stage / filename).write_bytes(contents.encode())
        old = Path(tmp) / "previous"
        if target.exists():
            target.rename(old)
        try:
            stage.rename(target)
        except BaseException:
            if old.exists():
                old.rename(target)
            raise


def _read(folder, filename):
    if filename not in ASSETS.values() and not re.fullmatch(r"methods/[\w.-]+\.py", filename):
        raise ValueError("Invalid image file reference")
    file = folder / filename
    if file.is_symlink() or file.parent.is_symlink():
        raise ValueError("Image files must be regular files")
    return file.read_bytes().decode()


def import_image(folder, source, *, lineage=None):
    """The caller explicitly trusts the reviewed image. Rebuild without calling constructors."""
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(folder)
    from .bundles import TRANSFER, unpack, install_activation
    if source.is_file():
        with TemporaryDirectory() as tmp:
            unpack(source, Path(tmp))
            return import_image(folder, Path(tmp), lineage=lineage)
    graph = json.loads((source / "image.json").read_bytes())
    transfer = graph["format"] == TRANSFER
    if transfer:
        activation = graph.pop("activation", None)
        graph["format"] = FORMAT
    if graph["format"] != FORMAT or graph["pyrsisto_commit"] != PIN:
        raise ValueError("Unsupported image or Pyrsisto revision")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "working"
        stage.mkdir(mode=0o700)
        path = stage / "desktop.db"
        with Storage(path) as db, db.transaction():
            sql = db._db
            nodes = graph["nodes"]
            if nodes["root"]["body"] != {}:
                raise ValueError("Invalid root")
            for node, record in nodes.items():
                if node != "root":
                    sql.execute("INSERT INTO pyrsist_nodes VALUES (?,?)",
                                (node, json.dumps(record["body"], allow_nan=False)))
            edges = []
            for node, record in nodes.items():
                for field in record["fields"]:
                    key = _decode(field["key"])
                    if "file" in field:
                        filename = field["file"]
                        text = _read(source, filename)
                        if filename.startswith("methods/"):
                            _Dict(db, node)[key] = db.Method(text)
                            continue
                        value = text
                    else:
                        value = field["value"]
                        if isinstance(value, dict) and "method" in value:
                            raise ValueError("Methods must use separate source files")
                    sql.execute("INSERT INTO entries VALUES (?,?,?)",
                                (node, key, json.dumps(value, allow_nan=False)))
                    if isinstance(value, dict) and "original_key" in value:
                        value = value["item"]
                    if isinstance(value, dict) and "ref" in value:
                        edges.append((node, key, value["ref"]))
                if isinstance(record["body"], list):
                    for i, item in enumerate(record["body"]):
                        if isinstance(item, dict) and "ref" in item:
                            edges.append((node, i, item["ref"]))
            for node, key, child in edges:
                owned = nodes[child].get("owner") == [node, _encode(key)]
                sql.execute("INSERT INTO refs VALUES (?,?,?,?)", (node, key, child, owned))
            rebuilt = _files(db, True)
            if json.loads(rebuilt["image.json"]) != graph:
                raise ValueError("Image graph or source paths do not round-trip")
            if lineage and "webjectsLineage" not in db:
                db.webjectsLineage = json.dumps(lineage)
            if transfer:
                install_activation(db, activation)
            write_json(approvals(path), sorted(db._trusted_methods))
        stage.rename(folder)
    return folder / "desktop.db"
