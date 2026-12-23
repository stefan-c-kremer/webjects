"""Local image installer. Never run an uploaded image in the library origin."""
from contextlib import ExitStack, closing
from io import BytesIO
import json
from pathlib import Path
import re
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import time
import zlib
from zipfile import ZIP_DEFLATED, ZipFile

from .bundles import MAX_BYTES, TRANSFER, unpack, validate_activation
from .image import connect, image_lock
from .upgrades import LINEAGES, UPGRADES, backup, upgrade
from .portable import ASSETS as BROWSER_FILES, FORMAT, PIN, import_image
from .server import Desktop, Handler
from .transport import HTTPS, local_certificate

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}")
UPLOAD_LIMIT = MAX_BYTES + 4 * 1024 * 1024
ASSETS = {"/": ("library.html", "text/html"), "/library.css": ("library.css", "text/css"),
          "/library.js": ("library.js", "text/javascript")}


class Library(HTTPS):
    max_body = UPLOAD_LIMIT + 1

    def __init__(self, root, port=0, certificate=None):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = root.resolve()
        self.certificate = certificate or local_certificate(self.root / ".webjects-tls")
        self.cert = self.certificate[0]
        self.launch = secrets.token_urlsafe(32)
        self.review = None
        self.desktops = {}
        self.stack = ExitStack()
        super().__init__(self.dispatch, port, *self.certificate)

    @property
    def url(self):
        return self.origin + "/#" + self.launch

    def dispatch(self, environ, start_response):
        return LibraryHandler(self, environ, start_response).respond()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.listener.close()
        self.stack.close()

    def installed(self):
        return sorted((item.name for item in self.root.iterdir()
                       if NAME.fullmatch(item.name) and not item.is_symlink()
                       and (item / "desktop.db").is_file()
                       and (item / "desktop.approvals.json").is_file()), key=str.casefold)

    def catalogue(self):
        root = Path(__file__).resolve().parents[1]
        return json.loads((root / "catalogue.json").read_bytes())["images"]

    def interfaces(self):
        # Older installations never recorded their origin. Compare only the UI
        # without executing image code or guessing from the editable folder name.
        root = Path(__file__).resolve().parents[1]
        interfaces = {}
        for entry in self.catalogue():
            source = (root / entry["source"]).resolve()
            if not source.is_relative_to((root / "images").resolve()):
                continue
            try:
                assets = tuple((source / f).read_bytes().decode() for f in BROWSER_FILES.values())
            except (OSError, UnicodeError):
                continue
            interfaces[assets] = entry["id"] if assets not in interfaces else None
        return interfaces

    def saved_copies(self):
        interfaces = self.interfaces()
        copies = []
        for name in self.installed():
            item = {"name": name, "state": "unknown", "interface": None}
            copies.append(item)
            path = self.root / name / "desktop.db"
            if path.is_symlink():
                continue
            try:
                with closing(sqlite3.connect(path.as_uri() + "?mode=ro", timeout=0.2, uri=True)) as db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    item["state"] = ("activate" if "webjects_activation" in tables else
                                     "login" if "webjects_passwords" in tables else "setup")
                    ref = db.execute("SELECT value FROM entries WHERE node='root' AND key='browser'").fetchone()
                    fields = dict(db.execute("SELECT key,value FROM entries WHERE node=?",
                                             (json.loads(ref[0])["ref"],)))
                    assets = tuple(json.loads(fields[key]) for key in BROWSER_FILES)
                    item["interface"] = interfaces.get(assets)
                    if 'id="course-open"' in json.loads(fields["html"]) and 'class="image">boot-003<' in json.loads(fields["html"]):
                        item["legacyAcademic"] = True
                    row = db.execute("SELECT value FROM entries WHERE node='root' AND key='webjectsLineage'").fetchone()
                    if row:
                        history = json.loads(json.loads(row[0]))
                        if history in LINEAGES.values():
                            item["history"] = history
                        else:
                            continue
                    if item.get("legacyAcademic"):
                        continue
                    current = item["interface"]
                    if current in UPGRADES and item.get("history", LINEAGES[current]) == LINEAGES[current]:
                        item["upgrade"] = UPGRADES[current]
            except (sqlite3.Error, ValueError, KeyError, TypeError, IndexError):
                continue
        return copies

    def template(self, image_id):
        """Review exactly the bundled bytes that will be installed."""
        item = next((entry for entry in self.catalogue() if entry["id"] == image_id), None)
        if item is None:
            raise ValueError("Unknown starter image.")
        root = Path(__file__).resolve().parents[1]
        source = (root / item["source"]).resolve()
        if not source.is_relative_to((root / "images").resolve()):
            raise ValueError("Invalid starter location.")
        stream = BytesIO()
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            for file in sorted(source.rglob("*")):
                if file.is_symlink():
                    raise ValueError("Unexpected link inside starter image.")
                if file.is_file():
                    archive.write(file, file.relative_to(source).as_posix())
        info = self.inspect(stream.getvalue())
        self.lineage = LINEAGES[image_id]
        return info

    def inspect(self, data):
        self.review = self.lineage = None
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            unpack(BytesIO(data), folder)
            graph = json.loads((folder / "image.json").read_bytes())
            if graph["format"] not in (FORMAT, TRANSFER) or graph["pyrsisto_commit"] != PIN:
                raise ValueError("Incompatible Webjects image or Pyrsisto revision.")
            private = graph["format"] == TRANSFER
            if private:
                validate_activation(graph.get("activation"))
            if not isinstance(graph["nodes"], dict) or "root" not in graph["nodes"]:
                raise ValueError("Missing image root.")
            files = sorted(f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file())
            ticket = secrets.token_urlsafe(24)
            self.review = (ticket, time.monotonic() + 1800, data, files)
            assets = tuple((folder / f).read_bytes().decode() for f in BROWSER_FILES.values())
            return dict(ticket=ticket, private=private, interface=self.interfaces().get(assets), files=files, objects=len(graph["nodes"]),
                        expires=graph["activation"]["expires"] if private else None)

    def reviewed(self, ticket):
        if not self.review or ticket != self.review[0] or time.monotonic() > self.review[1]:
            raise ValueError("Select the ZIP again to refresh your review.")
        return self.review[2:]

    def source(self, options):
        data, files = self.reviewed(options.get("ticket"))
        filename = options.get("file")
        if filename not in files:
            raise ValueError("Unknown image file.")
        with TemporaryDirectory() as tmp:
            unpack(BytesIO(data), Path(tmp))
            text = (Path(tmp) / filename).read_bytes().decode()
        if filename == "image.json":
            graph = json.loads(text)
            if "activation" in graph:
                graph["activation"] = "[private activation details hidden]"
            text = json.dumps(graph, indent=2)
        return text

    def folder(self, name):
        if not isinstance(name, str) or not NAME.fullmatch(name) or name != name.strip():
            raise ValueError("Choose a name of 1–64 letters, digits, spaces, underscores or hyphens. Start with a letter or digit.")
        return self.root / name

    def manage(self, options, upgrading):
        name = options.get("name")
        folder = self.folder(name)
        dest = self.folder(options.get("newName"))
        if name not in self.installed() or any((folder / f).is_symlink() for f in
                                               ("desktop.db", "desktop.approvals.json")):
            raise ValueError("Choose a valid saved copy.")
        if upgrading and options.get("target") not in UPGRADES.values():
            raise ValueError("Unknown upgrade.")
        if dest != folder and (dest.exists() or dest.is_symlink()):
            raise FileExistsError()
        if name in self.desktops:
            self.desktops.pop(name)[1].close()
        with image_lock(folder, exclusive=True):
            if dest != folder and (dest.exists() or dest.is_symlink()):
                raise FileExistsError()
            snapshot = backup(folder / "desktop.db") if upgrading else None
            if dest != folder:
                folder.rename(dest)
            try:
                if upgrading:
                    upgrade(dest / "desktop.db", options["target"])
            except BaseException:
                if dest != folder:
                    dest.rename(folder)
                raise
        return {"name": dest.name, "backup": str(snapshot) if snapshot else None}

    def select(self, options, install):
        name = options.get("name")
        folder = self.folder(name)
        if install:
            if options.get("trust") is not True:
                raise PermissionError()
            data, _ = self.reviewed(options.get("ticket"))
            if folder.exists() or folder.is_symlink():
                raise FileExistsError()
            with TemporaryDirectory() as tmp:
                unpack(BytesIO(data), Path(tmp))
                import_image(folder, Path(tmp), lineage=self.lineage)
            self.review = None
        elif name not in self.installed():
            raise ValueError("Choose an installed image.")
        path = folder / "desktop.db"
        if path.is_symlink() or (folder / "desktop.approvals.json").is_symlink():
            raise ValueError("Invalid working image.")
        if name not in self.desktops:
            with connect(path) as db:
                db.check_integrity()
            session = self.stack.enter_context(ExitStack())
            desktop = session.enter_context(Desktop(path, certificate=self.certificate))
            thread = Thread(target=desktop.serve_forever, daemon=True)
            thread.start()
            session.callback(thread.join)
            session.callback(desktop.shutdown)
            self.desktops[name] = desktop, session
        return self.desktops[name][0].url


class LibraryHandler(Handler):
    def do_GET(self):
        if self.path not in ASSETS:
            return self.reply(status=404)
        filename, mime = ASSETS[self.path]
        return self.reply(Path(__file__).with_name(filename).read_bytes(), mime)

    def do_POST(self):
        lib = self.server
        if (self.env.get("HTTP_ORIGIN") != lib.origin or not secrets.compare_digest(
                self.env.get("HTTP_AUTHORIZATION", "").encode(), ("Bearer " + lib.launch).encode())):
            return self.reply(status=403)
        upload = self.path == "/inspect"
        if self.env.get("CONTENT_TYPE") != ("application/zip" if upload else "application/json"):
            return self.reply(status=415)
        try:
            n = int(self.env.get("CONTENT_LENGTH", "0"))
            if not 0 < n <= (UPLOAD_LIMIT if upload else 4096):
                return self.reply(b"File or request too large.", status=413)
            body = self.env["wsgi.input"].read(n)
            if upload:
                result = lib.inspect(body)
            else:
                options = json.loads(body)
                if not isinstance(options, dict):
                    return self.reply(status=400)
                if self.path == "/list":
                    result = lib.saved_copies()
                elif self.path == "/catalogue":
                    result = lib.catalogue()
                elif self.path == "/template":
                    result = lib.template(options.get("id"))
                elif self.path == "/source":
                    result = lib.source(options)
                elif self.path in ("/rename", "/upgrade"):
                    result = lib.manage(options, self.path == "/upgrade")
                elif self.path in ("/open", "/install"):
                    result = lib.select(options, self.path == "/install")
                else:
                    return self.reply(status=404)
            return self.reply(json.dumps(result).encode(), "application/json")
        except FileExistsError:
            return self.reply(b"This name is already in use. Choose a different name.", status=409)
        except PermissionError:
            return self.reply(b"Confirm you trust this image and check folder permissions.", status=403)
        except (KeyError, TypeError, AttributeError, OSError, sqlite3.Error, RecursionError,
                zlib.error, OverflowError, IndexError):
            return self.reply(b"Cannot read this image. Check the Webjects ZIP and local storage.", status=400)
        except ValueError as exc:
            return self.reply(str(exc).encode(), status=400)
