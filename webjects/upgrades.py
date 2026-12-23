"""Narrow, local migrations between bundled Webjects starters."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import mkdtemp

from . import _Dict
from .image import BOOTSTRAP, approvals, connect, write_json
from .portable import ASSETS

def starter_graph(entries):
    """Each starter has one parent. A fork never becomes a routine upgrade."""
    parents = {item["id"]:item["parent"] for item in entries}
    if len(parents) != len(entries):
        raise ValueError("Duplicate starter ID")
    paths, upgrades = {}, {}
    for item in entries:
        name = item["id"]
        path = []
        node = name
        while node is not None:
            if node in path or node not in parents:
                raise ValueError("Invalid starter ancestry")
            path.append(node)
            node = parents[node]
        paths[name] = path[::-1]
        parent = parents[name]
        if parent and not item.get("fork"):
            if parent in upgrades:
                raise ValueError("Mark additional branches as forks")
            upgrades[parent] = name
    return paths, upgrades


_entries = json.loads((BOOTSTRAP.parents[1] / "catalogue.json").read_bytes())["images"]
LINEAGES, UPGRADES = starter_graph(_entries)


def backup(path):
    root = path.parent.parent / ".backups"
    if root.is_symlink():
        raise ValueError("Invalid backup location.")
    root.mkdir(mode=0o700, exist_ok=True)
    folder = Path(mkdtemp(prefix=path.parent.name + "-", dir=root))
    dest = folder / path.name
    dest.touch(mode=0o600)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source, \
            closing(sqlite3.connect(dest)) as target:
        source.backup(target)
    write_json(approvals(dest), json.loads(approvals(path).read_bytes()))
    return folder


def _refresh_shipped_methods(db, source, destination):
    """Reindent only approved methods that still match the previous starter."""
    nodes = json.loads((source / "image.json").read_bytes())["nodes"]
    for node, record in nodes.items():
        for field in record["fields"]:
            file = field.get("file", "")
            if not file.startswith("methods/") or file in (
                    "methods/system.respond.py", "methods/system.inspectObject.py"):
                continue
            obj = _Dict(db, node)
            key = field["key"]
            current = obj.get(key)
            old = (source / file).read_text()
            new = (destination / file).read_text()
            if file == "methods/system.evaluate.py" and getattr(current, "source", None) != old:
                # Owner setup injects the account names into the stock evaluator.
                prefix = "namespace = dict(db=db,"
                replacement = "namespace = dict(security=db.security, currentUser=ctx.user, db=db,"
                old = old.replace(prefix, replacement)
                new = new.replace(prefix, replacement)
            if getattr(current, "source", None) == old and current.digest in db._trusted_methods:
                obj[key] = db.Method(new)


def upgrade(path, target):
    """Caller holds the directory lock. Only add approvals for shipped methods."""
    if target not in UPGRADES.values():
        raise ValueError("Start a separate copy to use a fork.")
    history = LINEAGES[target]
    previous = history[-2]
    source = BOOTSTRAP if previous == "boot-000" else BOOTSTRAP.parent / previous
    destination = BOOTSTRAP.parent / target
    with connect(path) as db, db.transaction():
        db.check_integrity()
        if "webjectsLineage" in db and db.webjectsLineage != json.dumps(history[:-1]):
            raise ValueError("This copy has a different starter history.")

        def matches(name):
            file = source / "methods" / f"system.{name}.py"
            if not file.exists():
                return name not in db.system
            method = db.system.get(name)
            return (getattr(method, "source", None) == file.read_text()
                    and method.digest in db._trusted_methods)

        if (any(db.browser.get(k) != (source / f).read_text() for k, f in ASSETS.items())
                or not matches("respond") or not matches("inspectObject")):
            raise ValueError(f"The interface or system methods differ from {previous}. Upgrade stopped to preserve your edits.")
        if target == "boot-003" and "website" in db.application:
            raise ValueError("The application already uses website. Upgrade stopped to preserve that object.")
        if target == "boot-005":
            from .welcome import ensure_component
            if "cookieDisclosure" in db.application:
                raise ValueError("The application already has a cookieDisclosure. Your work was preserved.")
            ensure_component(db,"cookieDisclosure",destination)
        if target == "boot-004":
            from .welcome import ensure
            if "welcomePage" in db.application:
                raise ValueError("The application already has a welcomePage. Your work was preserved.")
            ensure(db)
        for key, filename in ASSETS.items():
            db.browser[key] = (destination / filename).read_text()
        if target == "boot-002":
            _refresh_shipped_methods(db, source, destination)
        for method in ("respond", "inspectObject"):
            db.system[method] = db.Method((destination / "methods" / f"system.{method}.py").read_text())
        db.webjectsLineage = json.dumps(history)
        db.check_integrity()
        write_json(approvals(path), sorted(db._trusted_methods))
