"""Offline integration checks for the source repository only. Uses a disposable Git remote."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backup_starters import snapshot, BRANCH

ROOT=Path(__file__).resolve().parent


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo=self.root/"images"
        self.remote=str(self.root/"origin.git")
        shutil.copy(ROOT/"catalogue.json",self.root)
        subprocess.run(["git","clone","-q","--bare","--no-local",str(ROOT/"images"),self.remote],check=True)
        self.git("--git-dir",self.remote,"update-ref",BRANCH,"refs/heads/main")
        self.git("clone","-q","--no-local",self.remote,str(self.repo))
        self.git("config","user.name","Backup Test")
        self.git("config","user.email","test@example.invalid")

    def git(self,*args):
        return subprocess.check_output(["git",*args],cwd=self.repo if self.repo.exists() else self.root).strip()

    def test_changed_then_unchanged(self):
        before=self.git("rev-parse","HEAD")
        (self.repo/"README.md").write_text("Unrelated change")
        self.git("add","README.md")
        index=self.git("write-tree")
        (self.root/"course.db").write_text("outside the submodule")
        css=self.repo/"boot-006/style.css"
        css.write_text(css.read_text()+"\n/* Backup test */\n")
        self.assertIsNone(snapshot(self.root,self.remote))
        result=snapshot(self.root,self.remote,publish=True)
        self.assertEqual(self.git("--git-dir",self.remote,"rev-parse",BRANCH),result.encode())
        self.assertEqual(self.git("--git-dir",self.remote,"diff","--name-only","main",BRANCH),b"boot-006/style.css")
        self.assertEqual(snapshot(self.root,self.remote,publish=True),result)
        self.assertEqual(self.git("write-tree"),index)
        self.assertEqual(self.git("rev-parse","HEAD"),before)
        self.assertEqual(self.git("--git-dir",self.remote,"rev-parse","main"),before)

    def test_rejects_unknown_and_sensitive_data(self):
        d=self.repo/"academic-006"
        extra=d/"private.db"
        extra.write_text("test")
        with self.assertRaises(ValueError):
            snapshot(self.root,self.remote,publish=True)
        extra.unlink()
        extra.symlink_to(d/"style.css")
        with self.assertRaises(ValueError):
            snapshot(self.root,self.remote,publish=True)
        extra.unlink()
        path=d/"image.json"
        graph=json.loads(path.read_bytes())
        graph["nodes"]["root"]["fields"].append({"key":"security","value":"test"})
        path.write_text(json.dumps(graph))
        with self.assertRaises(ValueError):
            snapshot(self.root,self.remote,publish=True)
        self.assertEqual(self.git("--git-dir",self.remote,"rev-parse",BRANCH),self.git("rev-parse","HEAD"))


if __name__=="__main__":
    unittest.main()
