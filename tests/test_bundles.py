import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from webjects.auth import Owner, verifier_for
from webjects.bundles import download, LIFETIME
from webjects.image import initialize, connect
from webjects.portable import import_image
from pyrsisto.access import grant


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = initialize(self.root / "sender")
        self.sender = Owner(self.path)
        self.name = "PRIVATE_SENDER_42"
        self.password = "temporary handoff phrase"
        self.new = "recipient permanent password"
        code, session = self.sender.setup(self.name, "old owner password")
        self.assertEqual(code, 200)
        self.session = session
        self.identity = self.sender.sessions[session][1:]
        with connect(self.path) as db:
            db.application.secret = "APP_SECRET_42"
            db.desktop.workspace.editor.value = "PRIVATE_EDITOR_42"
            db.desktop.workspace.output.value = "PRIVATE_TRANSCRIPT_42"
            self.record = verifier_for(db, self.name)

    def bundle(self, mode="private", clear=True):
        options = dict(mode=mode, clearApplication=clear, name="test-image")
        if mode == "private":
            options["temporary"] = self.password
        filename, body = download(self.path, self.identity, options)
        file = self.root / filename
        file.write_bytes(body)
        with ZipFile(file) as archive:
            data = b"".join(archive.read(key) for key in archive.namelist())
            for private in (self.name.encode(), self.record, self.record.hex().encode(),
                            self.password.encode(), b"PRIVATE_EDITOR_42", b"PRIVATE_TRANSCRIPT_42",
                            b"desktop.db", b"loopback.key", self.session.encode()):
                self.assertNotIn(private, data)
            self.assertEqual(b"APP_SECRET_42" in data, not clear)
            self.assertEqual("activation" in json.loads(archive.read("image.json")), mode == "private")
        return file

    def test_transfer(self):
        archive = self.bundle()
        target = import_image(self.root / "recipient", archive)
        auth = Owner(target)
        self.assertEqual(auth.status(), "activate")
        self.assertEqual(auth.setup("other", self.new)[0], 409)
        self.assertEqual(auth.login("other", self.password)[0], 403)
        self.assertEqual(auth.activate("other", self.password, self.password)[0], 400)
        self.assertEqual(auth.activate("other", self.new, "incorrect passphrase")[0], 403)
        self.assertEqual(auth.activate("other", self.new, self.password)[0], 429)
        auth.retry_at = 0
        with patch("webjects.auth.provision", side_effect=ValueError):
            with self.assertRaises(ValueError):
                auth.activate("other", self.new, self.password)
        self.assertEqual(auth.status(), "activate")
        status, session = auth.activate("other", self.new, self.password)
        self.assertEqual(status, 200)
        self.assertTrue(auth.active(session))
        self.assertEqual(auth.activate("other", self.new, self.password)[0], 409)
        self.assertEqual(Owner(target).login("other", self.password)[0], 403)
        self.assertEqual(Owner(target).login("other", self.new)[0], 200)
        with connect(target) as db:
            self.assertEqual(list(db.security.users), ["other"])
            self.assertEqual(db.security.principalOwner.username, "other")
            self.assertEqual(len(db.application), 0)
        with connect(self.path) as db:
            self.assertEqual(db.application.secret, "APP_SECRET_42")
            self.assertEqual(verifier_for(db, self.name), self.record)
            self.assertEqual(db.desktop.workspace.editor.value, "PRIVATE_EDITOR_42")
        self.assertTrue(self.sender.active(self.session))

    def test_public_and_access(self):
        target = import_image(self.root / "public", self.bundle("public", False))
        self.assertEqual(Owner(target).status(), "setup")
        with connect(target) as db:
            self.assertEqual(db.application.secret, "APP_SECRET_42")
        with connect(self.path) as db:
            grant(db, db.security, None, group="owners")
        with self.assertRaises(PermissionError):
            self.bundle()

    def test_expired_and_malformed(self):
        archive = self.bundle()
        auth = Owner(import_image(self.root / "receiver", archive))
        with patch("time.time", return_value=time.time() + LIFETIME + 5):
            self.assertEqual(auth.activate("other", self.new, self.password)[0], 403)
            with self.assertRaises(ValueError):
                import_image(self.root / "expired", archive)
        self.assertFalse((self.root / "expired").exists())
        with ZipFile(archive, "w") as bad:
            bad.writestr("../other", b"invalid")
        with self.assertRaises(ValueError):
            import_image(self.root / "bad", archive)
        self.assertFalse((self.root / "other").exists())

    def test_finder_repacked_private_transfer(self):
        original = self.bundle()
        repacked = self.root / "Finder.zip"
        with ZipFile(original) as source, ZipFile(repacked, "w") as target:
            for entry in ("Site 2/", "Site 2/methods/", "Site 2/.DS_Store",
                          "__MACOSX/Site 2/._image.json", "Site 2/._desktop.js", "Site 2/LICENSE"):
                target.writestr(entry, b"")
            for name in source.namelist():
                target.writestr("Site 2/" + name, source.read(name))
        owner = Owner(import_image(self.root / "repacked", repacked))
        self.assertEqual(owner.status(), "activate")
        self.assertEqual(owner.activate("new-owner", self.new, self.password)[0], 200)

    def test_archive_boundaries(self):
        from webjects.bundles import unpack
        archive = self.root / "test.zip"
        link = ZipInfo("site/desktop.js")
        link.external_attr = 0o120777 << 16
        for i, (entry, reason) in enumerate([
                ("site/../bad", "Unsafe"), ("site/methods/../../bad", "Unsafe"),
                ("other/image.json", "one image.json"), ("other/file", "outside"),
                ("site/unexpected.py", "unexpected.py"), (link, "file type"),
                ("site/Webjects Images.command", "runtime"),
                ("site/IMAGE.JSON", "Duplicate")]):
            destination = self.root / str(i)
            destination.mkdir()
            with ZipFile(archive, "w") as output:
                output.writestr("site/image.json", b"{}")
                output.writestr(entry, b"")
            with self.assertRaisesRegex(ValueError, reason):
                unpack(archive, destination)
