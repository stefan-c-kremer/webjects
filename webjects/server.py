"""Authenticated loopback transport exclusively for the owner's development desktop."""
import json
import multiprocessing
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer

from .image import connect
from .runtime import worker

FILES = {"/": ("html", "text/html"), "/style.css": ("css", "text/css"),
         "/desktop.js": ("script", "text/javascript")}


class Desktop(HTTPServer):
    def __init__(self, path, port=0):
        self.path = path
        self.process = None
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    @property
    def url(self):
        return self.origin + "/#" + self.token

    def stop_worker(self):
        if self.process:
            self.pipe.close()
            self.process.join(0.5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()
            self.process.close()
            self.process = None

    def interact(self, body):
        if not self.process:
            ctx = multiprocessing.get_context("spawn")
            self.pipe, child = ctx.Pipe()
            self.process = ctx.Process(target=worker, args=(self.path, child), daemon=True)
            self.process.start()
            child.close()
        try:
            self.pipe.send_bytes(body)
            if self.pipe.poll(30):
                return self.pipe.recv_bytes()
        except (EOFError, OSError):
            pass
        self.stop_worker()
        return b'{"error":"Worker stopped or exceeded 30 seconds. Reload before retrying."}'

    def server_close(self):
        self.stop_worker()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def reply(self, body=b"", mime="text/plain", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                         "object-src 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.valid_host() or self.path not in FILES:
            return self.reply(status=404)
        name, mime = FILES[self.path]
        with connect(self.server.path) as db:
            content = db.browser[name]
        self.reply(content.encode("utf-8"), mime)

    def do_POST(self):
        if (self.path != "/event" or not self.valid_host()
                or self.headers.get("Origin") != self.server.origin
                or not secrets.compare_digest(self.headers.get("Authorization", "").encode(),
                                              ("Bearer " + self.server.token).encode())
                or self.headers.get_content_type() != "application/json"):
            return self.reply(status=403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 1_048_576:
                return self.reply(status=413)
            body = self.rfile.read(n)
            if not isinstance(json.loads(body), (type(None), dict)):
                raise ValueError()
        except (TypeError, ValueError, RecursionError):
            return self.reply(status=400)
        self.reply(self.server.interact(body), "application/json")
