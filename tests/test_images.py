import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from webjects.image import BOOTSTRAP, initialize, connect
from webjects.portable import export_image, import_image
from webjects.runtime import handle


def files(folder):
    return {item.relative_to(folder).as_posix(): item.read_bytes()
            for item in folder.rglob("*") if item.is_file()}


class Images(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.path = initialize(self.base / "working")
        self.out = self.base / "src"

    def test_classless_object_roundtrip(self):
        from pyrsisto.ownership import CLASS_SLOT

        handle(self.path, dict(sender="desktop.workspace.execute", approve=True,
                               inputs={"desktop.workspace.editor": (
                                   "application.settings = db.Object()\n"
                                   "application.settings.title = 'My site'\n"
                                   "application.settings.heading = Method('def heading(self):\\n  return self.title.upper()')\n"
                                   "application.alias = application.settings")}))
        with connect(self.path) as db:
            identity = db.application.settings._id
            self.assertEqual(db.application.alias.heading(), "MY SITE")
        export_image(self.path, self.out)
        copy = import_image(self.base / "copy", self.out)
        with connect(copy) as db:
            self.assertEqual(db.application.settings._id, identity)
            self.assertEqual(db.application.alias._id, identity)
            for obj in (db.application, db.system, db.application.settings):
                self.assertNotIn(CLASS_SLOT, obj)
            db.application.alias.title = "Updated"
            self.assertEqual(db.application.settings.heading(), "UPDATED")
            self.assertIsInstance(db.desktop, db.classes.Page)

    def test_roundtrip_and_diff(self):
        export_image(self.path, self.out)
        self.assertEqual(files(self.out), files(BOOTSTRAP))
        original = files(self.out)
        change = """Button.render = Method('''
def render(self, path):
    return dict(kind='button', path=path, label=self.text.upper())
''')"""
        handle(self.path, dict(sender="desktop.workspace.execute", approve=True,
                              inputs={"desktop.workspace.editor": change}))
        export_image(self.path, self.out, update=True)
        updated = files(self.out)
        self.assertEqual([k for k in original if updated[k] != original[k]],
                         ["methods/classes.Button.render.py"])
        copy = import_image(self.base / "copy", self.out)
        view = handle(copy, None)
        self.assertEqual(view["children"][0]["children"][1]["label"], "DO IT")
        export_image(copy, self.base / "again")
        self.assertEqual(updated, files(self.base / "again"))

    def test_graph(self):
        with connect(self.path) as db:
            db.application.items_by_id = db.Dict()
            db.application.items_by_id[42] = db.desktop.workspace
            db.application.loop = db.application
            db.application.values_list = [db.desktop, b"abc", db.classes.TextArea]
            db.application.secret = "ordinary data"
            db.desktop.workspace.editor.value = "PRIVATE DRAFT"
            db.desktop.workspace.output.value = "PRIVATE TRANSCRIPT"
        export_image(self.path, self.out)
        self.assertNotIn(b"PRIVATE", (self.out / "image.json").read_bytes())
        copy = import_image(self.base / "copy", self.out)
        with connect(copy) as db:
            self.assertIs(db.application.items_by_id[42], db.desktop.workspace)
            self.assertIs(db.application.loop, db.application)
            self.assertIs(db.application.values_list[0], db.desktop)
            self.assertIs(db.application.values_list[2], db.classes.TextArea)
            self.assertEqual(db.application.values_list[1], b"abc")
            self.assertEqual(db.application.secret, "ordinary data")
            db.check_integrity()
        export_image(self.path, self.out, update=True, include_workspace=True)
        self.assertIn(b"PRIVATE TRANSCRIPT", (self.out / "image.json").read_bytes())

    def test_failure_preserves_work(self):
        export_image(self.path, self.out)
        with self.assertRaises(FileExistsError):
            import_image(self.path.parent, self.out)
        with self.assertRaises(FileExistsError):
            export_image(self.path, self.out)
        extra = self.out / "methods" / "notes.py"
        extra.write_text("personal notes")
        with self.assertRaises(ValueError):
            export_image(self.path, self.out, update=True)
        self.assertEqual(extra.read_text(), "personal notes")
        with connect(self.path) as db:
            db._db.execute("INSERT INTO members VALUES ('person','team')")
        with self.assertRaisesRegex(ValueError, "service data"):
            export_image(self.path, self.base / "unsafe")

    def test_invalid_image(self):
        shutil.copytree(BOOTSTRAP, self.out)
        file = self.out / "image.json"
        graph = json.loads(file.read_text())
        graph["nodes"]["root"]["fields"][0]["value"]["ref"] = "missing"
        file.write_text(json.dumps(graph))
        with self.assertRaises(KeyError):
            import_image(self.base / "copy", self.out)
        self.assertFalse((self.base / "copy").exists())

    def test_cli_and_image_defined_protocol(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", "-m", "webjects", *args],
                                  capture_output=True, timeout=10)
        image = self.base / "second"
        self.assertEqual(run(self.path.parent, "--export", self.out).returncode, 0)
        self.assertNotEqual(run(image, "--import-image", self.out).returncode, 0)
        (self.out / "methods/system.respond.py").write_text(
            'def respond(self, ctx): return {"kind": "inspector"}\n')
        (self.out / "style.css").write_text("body {color: navy}\n")
        result = run(image, "--import-image", self.out, "--trust-image")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(handle(image / "desktop.db", None), {"kind": "inspector"})
        with connect(image / "desktop.db") as db:
            self.assertIn("navy", db.browser.css)
