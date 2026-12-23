"""Authenticated loopback transport exclusively for the owner's development desktop."""
import json
import multiprocessing
import secrets
from pathlib import Path
from threading import Thread
from http import HTTPStatus
from wsgiref.headers import Headers

from .transport import HTTPS, local_certificate

from .auth import Owner
from .bundles import download
from .image import connect, image_lock
from .runtime import worker

FILES = {"/desktop": ("html", "text/html"), "/style.css": ("css", "text/css"),
         "/desktop.js": ("script", "text/javascript")}


class Desktop(HTTPS):
    def __init__(self, path, port=0, *, certificate=None):
        self.path = path
        self.process = None
        self.owner = Owner(path)
        cert, key = certificate or local_certificate(path.parent / ".webjects-tls")
        self.cert = cert
        self.certificate = cert, key
        self.preview = None
        self.portal = None
        super().__init__(self.dispatch, port, cert, key)

    def preview_site(self, files):
        from .website import Website
        if self.preview is None:
            self.preview = HTTPS(Website(files), 0, *self.certificate)
            self.preview_thread = Thread(target=self.preview.serve_forever, daemon=True)
            self.preview_thread.start()
        else:
            self.preview.app.files = files
        return self.preview.origin

    def open_course(self, options):
        from .course import Course, initialize
        path = self.path.parent / "course-demo.db"
        if path.is_symlink():
            raise ValueError("Invalid course location.")
        if not path.exists():
            if options.get("initialize") is not True:
                return {"setup": True}
            initialize(path, options.get("title"), "sample-instructor", demo=True)
        if not self.portal:
            app = Course(path, None, demo=True)
            self.demo_tokens = {secrets.token_urlsafe(32): name for name in
                                ("sample-instructor", "sample-ta", "sample-student", "other-student")}

            def demo(env, respond):
                bearer = env.get("HTTP_AUTHORIZATION", "").removeprefix("Bearer ")
                env["webjects.subject"] = self.demo_tokens.get(bearer)
                return app(env, respond)

            self.portal = HTTPS(demo, 0, *self.certificate)
            app.origin = self.portal.origin
            self.portal_thread = Thread(target=self.portal.serve_forever, daemon=True)
            self.portal_thread.start()
        return {"links": {name: self.portal.origin + "/#" + token
                          for token, name in self.demo_tokens.items()}}

    def dispatch(self, environ, start_response):
        return Handler(self, environ, start_response).respond()

    def __enter__(self):
        self.lock = image_lock(self.path.parent)
        self.lock.__enter__()
        return self

    def __exit__(self, *args):
        try:
            if self.portal:
                self.portal.shutdown()
                self.portal_thread.join()
                self.portal.listener.close()
            if self.preview:
                self.preview.shutdown()
                self.preview_thread.join()
                self.preview.listener.close()
            self.listener.close()
            self.stop_worker()
        finally:
            self.lock.__exit__(*args)

    @property
    def url(self):
        return self.origin + "/#" + self.owner.launch

    def stop_worker(self):
        if self.process:
            self.pipe.close()
            self.process.join(0.5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()
            self.process.close()
            self.process = None

    def interact(self, payload, identity):
        if not self.process:
            ctx = multiprocessing.get_context("spawn")
            self.pipe, child = ctx.Pipe()
            self.process = ctx.Process(target=worker, args=(self.path, child), daemon=True)
            self.process.start()
            child.close()
        try:
            self.pipe.send_bytes(json.dumps([identity, payload]).encode())
            if self.pipe.poll(30):
                return self.pipe.recv_bytes()
        except (EOFError, OSError):
            pass
        self.stop_worker()
        return b'{"error":"Worker stopped or exceeded 30 seconds. Reload before retrying."}'

class Handler:
    def __init__(self, server, environ, start_response):
        self.server = server
        self.env = environ
        self.start_response = start_response
        self.path = environ["PATH_INFO"]

    def respond(self):
        if "https://" + self.env.get("HTTP_HOST", "") != self.server.origin:
            return self.reply(status=403)
        if self.env["REQUEST_METHOD"] == "GET":
            return self.do_GET()
        if self.env["REQUEST_METHOD"] == "POST":
            return self.do_POST()
        return self.reply(status=405)

    def reply(self, body=b"", mime="text/plain", status=200, *, filename=None):
        headers = Headers()
        headers["Content-Type"] = mime if filename else mime + "; charset=utf-8"
        if filename:
            headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        headers["Content-Length"] = str(len(body))
        headers["Cache-Control"] = "no-store"
        headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
            "object-src 'none'; form-action 'none'")
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Referrer-Policy"] = "no-referrer"
        self.start_response(f"{status} {HTTPStatus(status).phrase}", headers.items())
        return [body]

    def do_GET(self):
        if self.path in ("/", "/setup", "/activate", "/login", "/login.js", "/login.css"):
            name, mime = {"/": ("launch.html", "text/html"),
                          "/setup": ("setup.html", "text/html"),
                          "/activate": ("activate.html", "text/html"),
                          "/login": ("login.html", "text/html"),
                          "/login.js": ("login.js", "text/javascript"),
                          "/login.css": ("login.css", "text/css")}[self.path]
            return self.reply(Path(__file__).with_name(name).read_bytes(), mime)
        if self.path not in FILES:
            return self.reply(status=404)
        name, mime = FILES[self.path]
        with connect(self.server.path) as db:
            content = db.browser[name]
            if self.path == "/desktop" and "security" in db:
                content = content.replace("</body>", db.security.manager + Path(__file__).with_name("export.html").read_text() + "</body>", 1)
            if self.path == "/style.css":
                content += Path(__file__).with_name("manager.css").read_text()
        if self.path == "/style.css":
            content += "\n#owner-export, #owner-users, #owner-lock {color:#162842; padding:6px 10px}"
        if self.path == "/desktop":
            content = content.replace("</head>", '<script defer src="/login.js"></script></head>', 1)
        return self.reply(content.encode("utf-8"), mime)

    def do_POST(self):
        if (self.env.get("HTTP_ORIGIN") != self.server.origin
                or self.env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json"):
            return self.reply(status=403)
        owner = self.server.owner
        auth = self.env.get("HTTP_AUTHORIZATION", "")
        if not auth.startswith("Bearer "):
            return self.reply(status=403)
        token = auth[7:]
        if self.path in ("/setup", "/activate", "/login", "/status"):
            if not secrets.compare_digest(token.encode(), owner.launch.encode()):
                return self.reply(status=403)
        elif self.path not in ("/event", "/logout", "/accounts", "/server-admin", "/export", "/website", "/open-course") or not owner.active(token):
            return self.reply(status=403)
        if self.path == "/logout":
            del owner.sessions[token]
            return self.reply()
        if self.path == "/status":
            return self.reply(owner.status().encode())
        try:
            n = int(self.env.get("CONTENT_LENGTH"))
            if not 0 < n <= 1_048_576:
                return self.reply(status=413)
            body = self.env["wsgi.input"].read(n)
            payload = json.loads(body)
            if self.path == "/server-admin":
                from .upgrades import backup
                try:
                    owner.manage(token,None)
                except PermissionError:
                    return self.reply(status=403)
                if payload not in ({"action":"status"},{"action":"backup"}):
                    return self.reply(status=400)
                path=self.server.path.resolve()
                info=dict(local=True,image=path.parent.name,bytes=path.stat().st_size)
                if payload["action"]=="backup":
                    info["saved"]=str(backup(path))
                return self.reply(json.dumps(info).encode(),"application/json")
            if self.path == "/open-course":
                if not isinstance(payload, dict):
                    return self.reply(status=400)
                try:
                    result = self.server.open_course(payload)
                except ValueError as error:
                    return self.reply(str(error).encode(), status=400)
                return self.reply(json.dumps(result).encode(), "application/json")
            if self.path == "/website":
                from .website import archive, build
                if not isinstance(payload, dict) or payload.get("mode") not in ("preview", "download"):
                    return self.reply(status=400)
                message = {"website": {"action": "release", "revision": payload.get("revision")}}
                result = json.loads(self.server.interact(message, owner.sessions[token][1:]))
                if "error" in result:
                    return self.reply(b"Reopen Website to load the latest saved pages.", status=409)
                files = build(result["view"])
                if payload["mode"] == "download":
                    return self.reply(archive(files), "application/zip", filename="website.zip")
                return self.reply(json.dumps(self.server.preview_site(files)).encode(), "application/json")
            if self.path == "/export":
                try:
                    filename, content = download(owner.path, owner.sessions[token][1:], payload)
                except PermissionError:
                    return self.reply(b"Export requires account management and approved methods.", status=403)
                except ValueError as exc:
                    return self.reply(str(exc).encode(), status=400)
                return self.reply(content, "application/zip", filename=filename)
            if self.path == "/activate" and isinstance(payload, dict):
                status, message = owner.activate(payload.get("username"), payload.get("password"),
                                                 payload.get("temporary"))
                return self.reply(message.encode(), status=status)
            if self.path == "/activate":
                return self.reply(status=400)
            if self.path in ("/setup", "/login"):
                action = owner.setup if self.path == "/setup" else owner.login
                if not isinstance(payload, dict):
                    raise ValueError()
                status, message = action(payload.get("username"), payload.get("password"))
                return self.reply(message.encode(), status=status)
            if self.path == "/accounts":
                try:
                    users = owner.manage(token, payload)
                except PermissionError:
                    return self.reply(status=403)
                except ValueError as exc:
                    return self.reply(str(exc).encode(), status=400)
                return self.reply(json.dumps(users).encode(), "application/json")
            if not isinstance(payload, (type(None), dict)):
                raise ValueError()
        except (TypeError, ValueError, RecursionError):
            return self.reply(status=400)
        return self.reply(self.server.interact(payload, owner.sessions[token][1:]), "application/json")
