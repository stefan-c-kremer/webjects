import json
import socket
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from webjects.image import initialize, connect, BOOTSTRAP
from webjects.runtime import handle
from webjects.server import Desktop


def click(source, mode="execute", approve=False, selection=""):
    return dict(sender="desktop.workspace." + mode, approve=approve,
                inputs={"desktop.workspace.editor": source}, selection=selection)


def controls(view):
    result = {view["path"]: view}
    for child in view.get("children", []):
        result.update(controls(child))
    return result


INSPECTOR = (Path(__file__).resolve().parents[1] / "examples" / "inspector.py").read_text()


class DesktopTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.path = initialize(self.folder / "work")

    def test_manifest_and_clean_distribution(self):
        with connect(self.path) as db:
            for table in ("credentials", "members", "grants"):
                self.assertEqual(db._db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
            self.assertEqual(len(db.classes), 6)
            self.assertFalse(hasattr(db.desktop, "inspector"))
            self.assertEqual(db.collect_orphans(), 0)

    def test_pristine_recovery(self):
        original = (BOOTSTRAP / "image.json").read_bytes()
        with self.assertRaises(FileExistsError):
            initialize(self.path.parent)
        handle(self.path, click("desktop.workspace.execute.text = 'Run'"))
        fresh = initialize(self.folder / "fresh")
        with connect(fresh) as db:
            self.assertEqual(db.desktop.workspace.execute.text, "Do it")
            db.check_integrity()
        self.assertEqual(original, (BOOTSTRAP / "image.json").read_bytes())

    def test_approval_restart_and_rollback(self):
        with connect(self.path) as db:
            identity = db.desktop.workspace.execute._id
        source = """classes.Button.render = Method('''
def render(self, path):
    return dict(path=path, kind="button", label=self.text.upper())
''')"""
        with self.assertRaises(PermissionError):
            handle(self.path, click(source))
        self.assertEqual(controls(handle(self.path, None))["desktop.workspace.execute"]["label"], "Do it")
        handle(self.path, click(source, approve=True))
        reopened = controls(handle(self.path, click("print(6*7)")))
        self.assertEqual(reopened["desktop.workspace.execute"]["label"], "DO IT")
        self.assertEqual(reopened["desktop.workspace.evaluate"]["label"], "PRINT IT")
        self.assertEqual(reopened["desktop.workspace.output"]["value"], "42")
        with connect(self.path) as db:
            self.assertEqual(identity, db.desktop.workspace.execute._id)
        for source, error in [("print(", SyntaxError), ("application.x=1;1/0", ZeroDivisionError),
                              ("desktop.workspace.editor.text=42", TypeError)]:
            with self.assertRaises(error):
                handle(self.path, click(source))
        with connect(self.path) as db:
            self.assertFalse(hasattr(db.application, "x"))
            self.assertEqual(db.desktop.workspace.output.value, "42")

    def test_build_inspector(self):
        handle(self.path, click(INSPECTOR, approve=True))
        message = dict(sender="desktop.inspector.inspect",
                       inputs={"desktop.inspector.name": "workspace"})
        def inspect():
            return controls(handle(self.path, message))["desktop.inspector.result"]["value"]
        self.assertIn("editor", inspect())
        handle(self.path, click("desktop.workspace.extra = Button('New')"))
        self.assertIn("extra", inspect())
        message["inputs"]["desktop.inspector.name"] = "missing"
        self.assertEqual("Missing", inspect())
        with connect(self.path) as db:
            self.assertEqual(db.desktop.inspector.name.value, "")
            self.assertEqual(db.desktop.inspector.result.value, "")

    def test_event_validation(self):
        for path in ("desktop", "desktop.workspace.output", "desktop.workspace.execute"):
            data = click("print(1)")
            data["inputs"][path] = "not permitted"
            with self.assertRaises(ValueError):
                handle(self.path, data)
        with self.assertRaises(ValueError):
            handle(self.path, click("1", selection="print('absent')"))

    def test_password_only_owner(self):
        from webjects.auth import Owner, derive
        password = "existing local password"
        salt = bytes(range(16))
        original = salt + derive(password, salt)
        legacy = self.path.with_suffix(".owner")
        legacy.write_bytes(original)
        owner = Owner(self.path)
        self.assertEqual(owner.login("owner", password)[0], 200)
        self.assertEqual(owner.login("someone", password)[0], 403)
        self.assertFalse(legacy.exists())
        self.assertEqual((legacy.parent / ".pre-security" / legacy.name).read_bytes(), original)

    def test_local_transport(self):
        with Desktop(self.path) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                context = ssl.create_default_context(cafile=str(server.cert))
                with socket.create_connection(server.listener.getsockname(), timeout=5) as raw:
                    raw.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                    try:
                        self.assertFalse(raw.recv(32).startswith(b"HTTP/"))
                    except ConnectionResetError:
                        pass
                with urlopen(server.origin, context=context, timeout=5) as page:
                    self.assertIn(b"Owner access", page.read())
                launch = server.owner.launch
                def send(route, token, payload=None, origin=server.origin):
                    headers = {"Origin": origin, "Authorization": "Bearer " + token,
                               "Content-Type": "application/json"}
                    with urlopen(Request(server.origin + route, json.dumps(payload).encode(),
                                         headers), context=context, timeout=10) as response:
                        return response.read().decode()

                password = dict(username="alice", password="temporary test phrase")
                for route, key, body in [("/setup", "unknown", password),
                                         ("/event", launch, click("application.changed=True"))]:
                    with self.assertRaises(HTTPError) as caught:
                        send(route, key, body)
                    caught.exception.close()
                    self.assertEqual(caught.exception.code, 403)
                self.assertIsNone(server.process)
                self.assertEqual(send("/status", launch), "setup")
                first = send("/setup", launch, password)
                self.assertEqual(send("/status", launch), "login")
                with self.assertRaises(HTTPError) as caught:
                    send("/setup", launch, dict(password, username="bob"))
                caught.exception.close()
                self.assertEqual(caught.exception.code, 409)
                send("/logout", first)
                session = send("/login", launch, password)
                def request(payload, origin=server.origin, token=session):
                    return json.loads(send("/event", token, payload, origin))

                for bad in (dict(origin="https://example.org"), dict(token="invalid"), dict(token=first), dict(token=launch)):
                    with self.assertRaises(HTTPError) as caught:
                        request(None, **bad)
                    caught.exception.close()
                    self.assertEqual(caught.exception.code, 403)
                self.assertIn("SyntaxError", request(click("1 = 2"))["error"])
                request(click(INSPECTOR, approve=True))
                server.stop_worker()
                self.assertIn("desktop.inspector.inspect", controls(request(None)["view"]))
                result = request(click("1+2\n4+5", "evaluate", selection="4+5"))
                self.assertEqual(controls(result["view"])["desktop.workspace.output"]["value"], "9")
                server.owner.sessions[session] = (0 - 901, *server.owner.sessions[session][1:])
                with self.assertRaises(HTTPError) as caught:
                    request(click("application.changed=True"))
                caught.exception.close()
                self.assertEqual(caught.exception.code, 403)
                # Keep both HTTPS attempts inside the one-second retry window.
                with patch("webjects.auth.time") as clock:
                    clock.monotonic.return_value = 100
                    for expected in (403, 429):
                        with self.assertRaises(HTTPError) as caught:
                            send("/login", launch, dict(password, username="wrong"))
                        caught.exception.close()
                        self.assertEqual(caught.exception.code, expected)
            finally:
                server.shutdown()
                thread.join()
