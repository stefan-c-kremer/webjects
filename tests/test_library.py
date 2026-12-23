import io
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from webjects.image import BOOTSTRAP
from webjects.library import Library


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = self.enterContext(Library(self.root))
        buf = io.BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
            for f in BOOTSTRAP.rglob("*"):
                if f.is_file():
                    archive.write(f, f.relative_to(BOOTSTRAP))
        self.data = buf.getvalue()

    def test_academic_branch(self):
        from webjects.upgrades import LINEAGES, starter_graph
        self.assertEqual(LINEAGES["academic-001"], LINEAGES["boot-003"] + ["academic-001"])
        paths, upgrades = starter_graph([
            dict(id="boot-003", parent=None),
            dict(id="academic-001", parent="boot-003", fork=True),
            dict(id="boot-004", parent="boot-003"),
            dict(id="academic-002", parent="boot-004", fork=True, overlay="academic-001"),
        ])
        self.assertEqual(upgrades, {"boot-003": "boot-004"})
        self.assertEqual(paths["academic-002"], ["boot-003", "boot-004", "academic-002"])
        base = BOOTSTRAP.parent / "boot-003"
        course = BOOTSTRAP.parent / "academic-001"
        self.assertNotIn('id="course-open"', (base / "index.html").read_text())
        self.assertIn('id="course-open"', (course / "index.html").read_text())
        self.assertTrue((course / "desktop.js").read_bytes().startswith((base / "desktop.js").read_bytes()))

    def test_review_and_install_constraints(self):
        info = self.lib.inspect(self.data)
        request = dict(ticket=info["ticket"], name="My Site")
        self.assertIn("def respond", self.lib.source(dict(request, file="methods/system.respond.py")))
        with self.assertRaises(PermissionError):
            self.lib.select(request, True)
        request["trust"] = True
        for bad in ("", "..", "../sibling", "/absolute", "bad/file", ".webjects-tls", "a" * 65):
            with self.assertRaises(ValueError):
                self.lib.select(dict(request, name=bad), True)
        original = self.root / "My Site"
        original.mkdir()
        (original / "keep").write_text("keep")
        with self.assertRaises(FileExistsError):
            self.lib.select(request, True)
        self.assertEqual((original / "keep").read_text(), "keep")
        self.lib.inspect(self.data)
        with self.assertRaises(ValueError):
            self.lib.select(dict(request, name="New"), True)
        self.assertFalse((self.root / "New").exists())

    def test_bundled_starter(self):
        self.assertIn("boot-000", [entry["id"] for entry in self.lib.catalogue()])
        for invalid in ("../bootstrap", "/tmp", None):
            with self.assertRaises(ValueError):
                self.lib.template(invalid)
        info = self.lib.template("boot-000")
        self.assertFalse(info["private"])
        self.assertIn("image.json", info["files"])
        self.assertEqual(self.lib.installed(), [])
        with self.assertRaises(PermissionError):
            self.lib.select(dict(ticket=info["ticket"], name="Starter"), True)

    def test_requires_local_authority(self):
        def call(origin, key):
            response = []
            env = dict(REQUEST_METHOD="POST", PATH_INFO="/inspect", HTTP_HOST=self.lib.origin[8:],
                       HTTP_ORIGIN=origin, HTTP_AUTHORIZATION="Bearer " + key,
                       CONTENT_TYPE="application/zip", CONTENT_LENGTH=str(len(self.data)),
                       **{"wsgi.input": io.BytesIO(self.data)})
            self.lib.dispatch(env, lambda status, headers: response.append(status))
            return response[0]
        self.assertTrue(call(self.lib.origin, "invalid").startswith("403"))
        self.assertTrue(call("https://example.com", self.lib.launch).startswith("403"))
        self.assertTrue(call(self.lib.origin, self.lib.launch).startswith("200"))

    def test_preserve_owner_and_work_on_upgrade(self):
        from webjects.auth import Owner
        from webjects.image import connect, initialize
        from webjects.runtime import handle

        path = initialize(self.root / "Original")
        credentials = ("test.owner", "local test password only")
        self.assertEqual(Owner(path).setup(*credentials)[0], 200)
        with connect(path) as db, db.transaction():
            db.desktop.workspace.editor.value = "saved script"
            db.application.example = 42
            owner = db.security.principalOwner._id
        result = self.lib.manage(dict(name="Original", newName="Site", target="boot-001"), True)
        for folder in (Path(result["backup"]), self.root / "Site"):
            path = folder / "desktop.db"
            self.assertEqual(Owner(path).login(*credentials)[0], 200)
            with connect(path) as db:
                self.assertEqual(db.security.principalOwner._id, owner)
                self.assertEqual(db.desktop.workspace.editor.value, "saved script")
                self.assertEqual(db.application.example, 42)
                self.assertEqual("inspectObject" in db.system, folder.name == "Site")
        self.lib.manage(dict(name="Site", newName="Renamed"), False)
        self.assertEqual(self.lib.saved_copies()[0]["history"], ["boot-000", "boot-001"])
        response = handle(self.root / "Renamed/desktop.db", {"inspect": ["classes", "Button", "render"]},
                          (credentials[0], owner))
        self.assertIn("def render(", response["text"])

        self.lib.manage(dict(name="Renamed", newName="Renamed", target="boot-002"), True)
        self.assertEqual(self.lib.saved_copies()[0]["history"], ["boot-000", "boot-001", "boot-002"])
        path = self.root / "Renamed/desktop.db"
        self.assertEqual(Owner(path).login(*credentials)[0], 200)
        with connect(path) as db:
            self.assertIn("\n  return", db.classes.Button.render.source)
            self.assertIn("\n  import io", db.system.evaluate.source)
            self.assertIn("security=db.security", db.system.evaluate.source)
        self.assertIsNotNone(handle(path, {"inspect": ["application", "example"]}, (credentials[0], owner))["edit"])

    def test_upgrade_conflicts_do_not_replace_data(self):
        from webjects.image import connect, image_lock, initialize

        path = initialize(self.root / "Original")
        with connect(path) as db, db.transaction():
            db.browser.script = "local edits"
        options = dict(name="Original", newName="Next", target="boot-001")
        with image_lock(path.parent), self.assertRaisesRegex(ValueError, "launchers"):
            self.lib.manage(options, True)
        with self.assertRaisesRegex(ValueError, "edits"):
            self.lib.manage(options, True)
        with connect(path) as db:
            self.assertEqual(db.browser.script, "local edits")
            self.assertNotIn("inspectObject", db.system)
        self.assertFalse((self.root / "Next").exists())
        with self.assertRaises(ValueError):
            self.lib.manage(dict(options, newName="../Outside"), False)
        (self.root / "Next").mkdir()
        with self.assertRaises(FileExistsError):
            self.lib.manage(options, False)
