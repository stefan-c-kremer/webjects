"""Owner downloads and bounded ZIP import for portable text images."""
import io
import json
import re
import time
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from . import Storage
from .auth import make_verifier, password_error
from .image import approvals
from .portable import _files, ASSETS
from .security import authorized, strip_accounts
from pyrsisto.ownership import DeletionError

TRANSFER = "webjects-transfer-1"
MAX_BYTES = 64 * 1024 * 1024
MAX_FILES = 4096
LIFETIME = 7 * 24 * 3600


def download(path, identity, options):
    if not isinstance(options, dict):
        raise ValueError("Choose export options.")
    name = options.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Use up to 64 letters, digits, underscores or hyphens, starting with a letter or digit.")
    mode = options.get("mode")
    if mode not in ("public", "private") or type(options.get("clearApplication")) is not bool:
        raise ValueError("Choose an export mode and application settings.")
    password = options.get("temporary")
    if mode == "private":
        error = password_error(password)
        if error:
            raise ValueError(error)
    elif password is not None:
        raise ValueError("A public image cannot contain an activation password.")

    pins = json.loads(approvals(path).read_text())
    with Storage(path, readonly=True, trusted_methods=pins) as db, Storage(trusted_methods=pins) as snapshot:
        db._db.backup(snapshot._db)
        with snapshot.transaction():
            if not authorized(snapshot, *identity, manage=True):
                raise PermissionError("Account management permission required.")
            try:
                if options["clearApplication"]:
                    snapshot.delete("application", recursive=True)
                    snapshot.application = snapshot.Object()
                strip_accounts(snapshot)
            except DeletionError as exc:
                raise ValueError("Other objects reference data selected for removal. Review those links first.") from exc
            snapshot._db.execute("DELETE FROM credentials")
            files = _files(snapshot, include_workspace=False)
    if mode == "private":
        graph = json.loads(files["image.json"])
        graph["format"] = TRANSFER
        graph["activation"] = dict(verifier=make_verifier(password).hex(),
                                   expires=int(time.time()) + LIFETIME)
        files["image.json"] = json.dumps(graph, indent=2, sort_keys=True) + "\n"
    if len(files) > MAX_FILES or sum(len(v.encode()) for v in files.values()) > MAX_BYTES:
        raise ValueError("Image exceeds the ZIP limit of 64 MiB or 4,096 files.")
    stream = io.BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for filename, text in sorted(files.items()):
            archive.writestr(filename, text.encode())
    return f"{name}-{mode}.zip", stream.getvalue()


def image_entries(entries):
    """Resolve one optional enclosing folder before applying the image allowlist."""
    paths = []
    for item in entries:
        name = item.filename
        path = name.removesuffix("/")
        parts = path.split("/")
        if (item.orig_filename != name or "\\" in path or ":" in path
                or any(part in ("", ".", "..") for part in parts)
                or any(not part.isprintable() for part in parts)):
            raise ValueError(f"Unsafe ZIP path: {name[:120]!r}")
        kind = (item.external_attr >> 16) & 0o170000
        if kind not in (0, 0o040000 if item.is_dir() else 0o100000):
            raise ValueError(f"Unsupported ZIP file type: {name[:120]!r}")
        if parts[0] == "__MACOSX" or parts[-1] == ".DS_Store" or parts[-1].startswith("._"):
            continue
        paths.append((item, parts))

    if any(parts[-1] in ("Webjects.command", "Webjects Images.command") for _, parts in paths):
        raise ValueError("This ZIP contains the Webjects runtime. Unzip it and open Webjects Images.command, then choose the separate image ZIP from Export.")
    manifests = [parts for item, parts in paths if not item.is_dir() and parts[-1] == "image.json"]
    if len(manifests) != 1 or len(manifests[0]) > 2:
        raise ValueError("Choose a ZIP containing one image.json at the top level or inside one folder.")
    prefix = manifests[0][:-1]
    seen = set()
    for item, parts in paths:
        if parts[:len(prefix)] != prefix:
            raise ValueError(f"Unexpected file outside the image folder: {item.filename[:120]!r}")
        name = "/".join(parts[len(prefix):])
        if item.is_dir() and name in ("", "methods"):
            continue
        if name.casefold() in seen:
            raise ValueError(f"Duplicate image file: {name[:120]!r}")
        seen.add(name.casefold())
        if item.is_dir() or (name not in ("image.json", "LICENSE", *ASSETS.values())
                             and not re.fullmatch(r"methods/[\w.-]+\.py", name)):
            raise ValueError(f"Unexpected path in image archive: {item.filename[:120]!r}")
        if item.flag_bits & 1 or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise ValueError("Use an unencrypted ZIP with stored or deflated files.")
        yield item, name


def unpack(source, destination):
    """Write only known text image paths into a new private staging directory."""
    try:
        with ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_BYTES:
                raise ValueError("Image archive too large")
            (destination / "methods").mkdir()
            for item, name in image_entries(entries):
                with (destination / name).open("xb") as output:
                    output.write(archive.read(item))
    except BadZipFile as exc:
        raise ValueError("Invalid image ZIP") from exc


def validate_activation(activation):
    if (not isinstance(activation, dict) or set(activation) != {"verifier", "expires"}
            or not isinstance(activation["verifier"], str)
            or not re.fullmatch("[0-9a-f]{96}", activation["verifier"])
            or type(activation["expires"]) is not int
            or not time.time() < activation["expires"] <= time.time() + LIFETIME + 300):
        raise ValueError("Invalid or expired transfer. Ask for a new private export.")


def install_activation(db, activation):
    validate_activation(activation)
    if "security" in db or "User" in db.classes or "Group" in db.classes:
        raise ValueError("Transfer must contain a sanitized image")
    db._db.execute("CREATE TABLE webjects_activation (verifier BLOB NOT NULL, expires INTEGER NOT NULL)")
    db._db.execute("INSERT INTO webjects_activation VALUES (?,?)",
                   (bytes.fromhex(activation["verifier"]), activation["expires"]))
