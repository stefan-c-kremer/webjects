import tempfile
import unittest
from pathlib import Path

from webjects.auth import Owner, make_verifier
from webjects.image import connect, initialize
from webjects.portable import export_image, import_image
from webjects.security import GROUPS
from webjects.runtime import handle
from pyrsisto.access import grant


class ImageSecurity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = initialize(self.root / "local")
        self.legacy = self.path.with_suffix(".owner")
        self.name = "local-principal"
        self.password = "disposable test password"
        self.legacy.write_bytes(make_verifier(self.password) + self.name.encode())

    def test_migrate_and_export(self):
        auth = Owner(self.path)
        self.assertFalse(self.legacy.exists())
        with connect(self.path) as db:
            security = db.security
            self.assertIsInstance(security.principalOwner, db.classes.User)
            self.assertIsInstance(security.groups.owners, db.classes.Group)
            self.assertEqual(set(security.groups), set(GROUPS))
            self.assertEqual(security.principalOwner._id, security.groups.owners.members[self.name]._id)
            self.assertEqual(db.collect_orphans(), 0)
        with self.assertRaises(PermissionError):
            handle(self.path, None)
        out = self.root / "text"
        export_image(self.path, out)
        self.assertNotIn(self.name, (out / "image.json").read_text())
        other = import_image(self.root / "other", out)
        self.assertFalse(Owner(other).configured())
        self.assertEqual(auth.setup("changed", self.password)[0], 409)
        self.assertEqual(Owner(self.path).login(self.name, self.password)[0], 200)

    def test_owners_and_revocation(self):
        auth = Owner(self.path)
        _, key = auth.login(self.name, self.password)
        with self.assertRaises(ValueError):
            auth.manage(key, dict(action="disable", username=self.name))
        for name, group in (("alice", "owners"), ("bob", "editors")):
            auth.manage(key, dict(action="create", username=name, group=group, password=self.password))
        code, second = auth.login("alice", self.password)
        self.assertEqual(code, 200)
        self.assertTrue(auth.active(second))
        auth.manage(key, dict(action="disable", username="alice"))
        self.assertFalse(auth.active(second))
        self.assertEqual(Owner(self.path).login("alice", self.password)[0], 403)
        self.assertEqual(Owner(self.path).login("bob", self.password)[0], 403)
        auth.manage(key, dict(action="enable", username="alice"))
        self.assertFalse(auth.active(second))
        self.assertEqual(auth.login("alice", self.password)[0], 200)
        with connect(self.path) as db:
            grant(db, db.desktop.workspace, None, group="owners")
        self.assertFalse(auth.active(key))
        self.assertEqual(auth.login(self.name, self.password)[0], 403)

    def test_incomplete_credentials_do_not_reopen_setup(self):
        auth = Owner(self.path)
        with connect(self.path) as db:
            db._db.execute("DELETE FROM webjects_passwords")
        self.assertTrue(auth.configured())
        self.assertEqual(auth.setup("replacement", self.password)[0], 409)
        self.assertEqual(auth.login(self.name, self.password)[0], 403)

    def test_conflict_preserves_original(self):
        with connect(self.path) as db:
            db.classes.User = db.Class("User")
        data = self.legacy.read_bytes()
        with self.assertRaises(ValueError):
            Owner(self.path)
        self.assertEqual(data, self.legacy.read_bytes())
        with connect(self.path) as db:
            self.assertNotIn("security", db)
            db.check_integrity()
