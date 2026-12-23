import tempfile
import unittest
from pathlib import Path

from webjects.auth import Owner
from webjects.image import BOOTSTRAP, connect
from webjects.portable import import_image, export_image
from webjects.runtime import handle


class InspectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = import_image(self.root / "work", BOOTSTRAP.parent / "boot-001")
        auth = Owner(self.path)
        status, key = auth.setup("inspector.owner", "disposable test passphrase")
        self.assertEqual(status, 200)
        self.identity = auth.sessions[key][1:]

    def inspect(self, *parts):
        return handle(self.path, {"inspect": list(parts)}, self.identity)

    def test_inheritance_and_identity(self):
        button = self.inspect("desktop", "workspace", "execute")
        self.assertEqual(button["kind"], "Button")
        origins = {row["key"]: row["origin"] for row in button["rows"]}
        self.assertEqual(origins["visible"], "Webject")
        self.assertEqual(origins["render"], "Button")
        self.assertEqual(origins["onclick"], "")
        self.assertIn("def render(", self.inspect("classes", "Button", "render")["text"])
        self.assertEqual(self.inspect("security", "principalOwner")["identity"],
                         self.inspect("security", "groups", "owners", "members", "inspector.owner")["identity"])
        self.assertEqual(self.inspect("security", "principalOwner", "username")["text"], "inspector.owner")

    def test_no_execution_or_edits(self):
        with connect(self.path) as db:
            db.application.items_by_id = {12: ["one", "two"]}
            db.application.loop = db.application
            db.desktop.workspace.editor.value = "unsaved example"
            db.desktop.workspace.output.value = "keep this"
        self.assertEqual(self.inspect("application", "items_by_id", 12, 1)["text"], "two")
        self.assertEqual(self.inspect("application")["identity"], self.inspect("application", "loop")["identity"])
        for forbidden in (["_db"], ["classes", "Button", "__mro__"], ["desktop.workspace.execute()"]):
            with self.assertRaises(ValueError):
                self.inspect(*forbidden)
        with self.assertRaises(PermissionError):
            handle(self.path, {"inspect": []})
        self.assertIn("def onclick", self.inspect("desktop", "workspace", "execute", "onclick")["text"])
        with connect(self.path) as db:
            self.assertEqual(db.desktop.workspace.editor.value, "unsaved example")
            self.assertEqual(db.desktop.workspace.output.value, "keep this")

    def test_export_preserves_tool(self):
        export_image(self.path, self.root / "export")
        other = import_image(self.root / "copy", self.root / "export")
        self.assertIn("def inspectObject", handle(other, {"inspect": ["system", "inspectObject"]})["text"])


class EditingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = import_image(self.root / "work", BOOTSTRAP.parent / "boot-002")
        owner = Owner(self.path)
        _, key = owner.setup("editor.owner", "temporary test passphrase")
        self.identity = owner.sessions[key][1:]

    def read(self, path):
        return handle(self.path, dict(inspect=path), self.identity)

    def change(self, path, value, approve=False):
        return dict(inspect=path, edit=value, approve=approve,
                    revision=self.read(path)["edit"]["revision"])

    def test_fields(self):
        with connect(self.path) as db:
            db.application.data = ["hello", 1, 3.5, True]
            db.application.alias = db.security.principalOwner
        for index, value in enumerate(["updated", "12", "5.25", "False"]):
            path = ["application", "data", index]
            message = self.change(path, value)
            with self.assertRaises(PermissionError):
                handle(self.path, message)
            handle(self.path, message, self.identity)
            self.assertEqual(self.read(path)["text"], value)
            with self.assertRaisesRegex(ValueError, "changed"):
                handle(self.path, message, self.identity)
        for path in ([], ["format_version"], ["browser", "html"], ["application", "alias", "enabled"]):
            self.assertIsNone(self.read(path)["edit"])
            with self.assertRaises(PermissionError):
                handle(self.path, dict(inspect=path, edit="False", approve=True), self.identity)
        for index, value in [(1, "1+2"), (2, "nan"), (3, "0")]:
            with self.assertRaises(ValueError):
                handle(self.path, self.change(["application", "data", index], value), self.identity)

    def test_inherited_method(self):
        path = ["desktop", "workspace", "execute", "render"]
        old = self.read(path)
        self.assertEqual(old["edit"]["origin"], "Button")
        source = old["text"].replace("label=self.text", 'label="Test label"')
        with self.assertRaises(PermissionError):
            handle(self.path, self.change(path, source), self.identity)
        with self.assertRaises(SyntaxError):
            handle(self.path, self.change(path, "def render(", True), self.identity)
        self.assertEqual(old, self.read(path))
        handle(self.path, self.change(path, source, True), self.identity)
        self.assertEqual(self.read(["classes", "Button", "render"])["text"], source)
        self.assertIn("Test label", str(handle(self.path, None, self.identity)))
        export_image(self.path, self.root / "export")
        other = import_image(self.root / "copy", self.root / "export")
        self.assertEqual(handle(other, dict(inspect=path))["text"], source)

    def mutate(self, path, **args):
        message = dict(inspect=path, parent=self.read(path)["identity"], **args)
        return handle(self.path, message, self.identity)

    def test_create_and_delete(self):
        for path in (["application"], ["classes", "Button"], ["desktop", "workspace", "execute"]):
            self.mutate(path, operation="create", name="count", kind="int", value="12")
            self.assertEqual(self.read(path + ["count"])["text"], "12")
            with self.assertRaises(ValueError):
                self.mutate(path, operation="create", name="count", kind="str", value="second")
            create = dict(operation="create", name="answer", kind="Method",
                          value="def answer(self):\n    return self.count + 30")
            with self.assertRaises(PermissionError):
                self.mutate(path, **create)
            self.mutate(path, approve=True, **create)
            with connect(self.path) as db:
                obj = db.application if path[0] == "application" else db.desktop.workspace.execute
                self.assertEqual(obj.answer(), 42)
            for key in ("answer", "count"):
                row = next(r for r in self.read(path)["rows"] if r["key"] == key)
                self.assertTrue(row["deletion"])
                self.mutate(path, operation="delete", name=key, revision=row["deletion"])
                self.assertFalse(any(r["key"] == key for r in self.read(path)["rows"]))

    def test_reject_unsafe_changes(self):
        create = dict(operation="create", kind="str", value="a")
        path = ["application"]
        for name in ("", "_private", "bad name", "class", "__getattr__"):
            with self.assertRaises(ValueError):
                self.mutate(path, name=name, **create)
        with self.assertRaises(PermissionError):
            handle(self.path, dict(inspect=path, name="test", parent=self.read(path)["identity"], **create))
        for locked in (["security"], ["browser"], ["security", "principalOwner"]):
            with self.assertRaises(PermissionError):
                self.mutate(locked, name="test", **create)
        for obj, key in ((["system"], "respond"), (["desktop","workspace","execute"], "visible"),
                         (["classes", "Button"], "render"), ([], "desktop")):
            row = next(r for r in self.read(obj)["rows"] if r["key"] == key)
            self.assertIsNone(row["deletion"])
            with self.assertRaises(PermissionError):
                self.mutate(obj, operation="delete", name=key, revision=None)
        self.mutate(path, name="example", **create)
        token = next(r for r in self.read(path)["rows"] if r["key"] == "example")["deletion"]
        handle(self.path, self.change(path+["example"], "changed"), self.identity)
        with self.assertRaises(ValueError):
            self.mutate(path, operation="delete", name="example", revision=token)
        self.assertEqual(self.read(path+["example"])["text"], "changed")

    def test_two_space_methods_and_export(self):
        import ast
        for file in (BOOTSTRAP.parent / "boot-002/methods").glob("*.py"):
            source = file.read_text()
            self.assertEqual(ast.parse(source).body[0].body[0].col_offset, 2, file.name)
        with connect(self.path) as db:
            self.assertIn("security=db.security", db.system.evaluate.source)
        export_image(self.path, self.root / "formatted")
        self.assertEqual((self.root / "formatted/methods/system.evaluate.py").read_text(),
                         (BOOTSTRAP.parent / "boot-002/methods/system.evaluate.py").read_text())

    def test_method_syntax(self):
        import shutil
        from unittest.mock import patch
        message = {"highlightPython": 'def greet(self):\n  """hello\n  🌿"""\n  return 42 # sample\n'}
        with self.assertRaises(PermissionError):
            handle(self.path, message)
        with patch("webjects.highlight.shutil.which", return_value=None):
            self.assertIsNone(handle(self.path, message, self.identity))
        if shutil.which("vim"):
            runs = handle(self.path, message, self.identity)
            self.assertEqual("".join(text for group, text in runs), message["highlightPython"])
            self.assertIn(["Function", "greet"], runs)
            self.assertIn(["Number", "42"], runs)
            self.assertIn(["String", '  🌿"""'], runs)

    def test_live_check(self):
        def check(source):
            return handle(self.path, {"checkMethod": source}, self.identity)

        with self.assertRaises(PermissionError):
            handle(self.path, {"checkMethod": "def example(self): pass"})
        with connect(self.path) as db:
            before = set(db._trusted_methods)
        self.assertEqual(check("def test(self):\n  raise Exception()"), {"ok": True})
        self.assertIn("self", check("def test(): pass")["message"])
        bad = check("def test(self):\n  if self.name\n    return 1")
        self.assertEqual((bad["line"], bad["column"]), (2, 15))
        self.assertIn(":", bad["message"])
        bad = check("\n    def test(self):\n      if '🌸'\n        pass")
        self.assertEqual((bad["line"], bad["column"]), (3, 13))
        self.assertIn("indent", check("def test(self):\npass")["message"])
        with connect(self.path) as db:
            self.assertEqual(before, db._trusted_methods)

    def test_docstrings(self):
        def docs(source, **opts):
            return handle(self.path, dict(checkMethod=source, documentation=True, **opts), self.identity)

        text = 'Greet a visitor.\n\nExamples\n  >>> print("🌸")\n  """ and C:\\path'
        for src in ("def greet(self):\n  # kept\n  return 42\n",
                    "def greet(self,\n          name='hi'):\n  return 42\n",
                    "def greet(self): return 42\n"):
            self.assertIsNone(docs(src)["doc"])
            added = docs(src, docEdit=text)["source"]
            self.assertEqual(docs(added)["doc"], text)
            updated = docs(added, docEdit="New summary.")["source"]
            self.assertEqual(docs(updated)["doc"], "New summary.")
            self.assertEqual(docs(updated, docEdit=None)["source"], src)
        only = 'def greet(self):\n  "Only a docstring"\n'
        self.assertEqual(docs(only, docEdit=None)["source"], "def greet(self):\n  pass\n")
        path = ["classes","Button","render"]
        source = docs(self.read(path)["text"], docEdit=text)["source"]
        handle(self.path, self.change(path, source, True), self.identity)
        row = next(r for r in self.read(["desktop","workspace","execute"])["rows"] if r["key"]=="render")
        self.assertEqual(row["summary"], "Greet a visitor.")
        self.assertEqual(docs(self.read(path)["text"])["doc"], text)
