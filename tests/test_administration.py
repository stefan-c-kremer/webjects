from contextlib import closing
import socket
import socketserver
import threading
import os
import json
import sqlite3
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deployment import supervisor as host
from webjects import administration
from webjects.upgrades import LINEAGES
from webjects.image import BOOTSTRAP


class SupervisorTests(TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(TemporaryDirectory()))
        self.units=[self.root/"course",self.root/"worker"]
        self.releases={"first":"sha256:"+"a"*64,"second":"sha256:"+"b"*64}
        for unit in self.units:
            unit.write_text("ExecStart="+self.releases["first"])
        (self.root/"releases.json").write_text(json.dumps(self.releases))
        (self.root/"sources").mkdir()
        self.enterContext(patch.multiple(host,STATE=self.root,COPIES=self.root,UNITS=self.units,LOCK=self.root/"lock"))
        self.enterContext(patch.object(host,"running",return_value=self.releases["first"]))
        self.run_cmd=self.enterContext(patch.object(host,"run",return_value=self.releases["second"]))
        self.manager=host.Supervisor()

    def test_inheritance(self):
        self.assertEqual(LINEAGES["academic-006"],LINEAGES["boot-006"]+["academic-006"])
        for name in ["desktop.js","style.css"]:
            self.assertTrue((BOOTSTRAP.parent/"academic-006"/name).read_bytes().startswith((BOOTSTRAP.parent/"boot-006"/name).read_bytes()))

    def test_denied_inputs(self):
        for op in ({"action":"exec"},{"action":"status","actor":"someone"},
                   {"action":"source","target":"../etc"},{"action":"backup"}):
            with self.assertRaises(ValueError):
                administration.request(self.root,"example",op)
        self.assertIn("error",self.manager.handle(dict(action="source",actor="example",target="../../tmp")))
        self.run_cmd.return_value="123"
        self.assertTrue(host.trusted_peer(123,65532))
        self.assertFalse(host.trusted_peer(124,65532))
        self.assertFalse(host.trusted_peer(123,0))

    def test_linux_peer_credentials(self):
        if not hasattr(socket,"SO_PEERCRED") or os.getuid()!=65532:
            self.skipTest("Requires the Linux test container's application uid")
        path=self.root/"administration.sock"
        def inspect(*args,**kwargs):
            if "inspect" in args and "{{.State.Pid}}" in args:
                return str(os.getpid())
            return "active"
        self.run_cmd.side_effect=inspect
        with socketserver.UnixStreamServer(str(path),host.Handler) as listener:
            listener.manager=self.manager
            thread=threading.Thread(target=listener.handle_request,daemon=True)
            thread.start()
            status=administration.request(self.root,"example",dict(action="status"))
            thread.join(3)
            self.assertEqual(status["release"],"first")
            self.assertFalse(thread.is_alive())

    def test_catalogue_is_operator_only(self):
        image="sha256:"+"c"*64
        self.run_cmd.return_value=image
        with self.assertRaises(ValueError):
            host.approve("first",image)
        host.approve("third",image)
        self.assertEqual(host.registry()["third"],image)
        for value in ("../third","alias"):
            with self.assertRaises(ValueError):
                host.approve(value,image)
        self.assertIn("error",self.manager.handle(dict(action="approve",actor="example")))

    def test_confirmation(self):
        def issue():
            return self.manager.handle(dict(action="status",actor="example"))["ticket"]
        with patch.object(host.threading,"Thread") as launch:
            for action,target in (("install","unknown"),("restore","first"),("restart","other"),("rollback","")):
                self.assertIn("error",self.manager.handle(dict(action=action,actor="example",target=target,ticket=issue())))
            change=dict(action="install",actor="example",target="second",ticket=issue())
            with patch.object(host.time,"monotonic",return_value=10**13):
                self.assertIn("error",self.manager.handle(change))
            change["ticket"]=issue()
            self.assertIn("error",self.manager.handle(dict(change,actor="someone")))
            self.assertTrue(self.manager.handle(change)["accepted"])
            self.assertIn("error",self.manager.handle(change))
            launch.return_value.start.assert_called_once()

    def test_failed_switch_recovers_data_and_both_units(self):
        with patch.object(host,"stop"),patch.object(host,"snapshot",return_value={"id":"safe"}), \
             patch.object(host,"restore") as restore,patch.object(host,"start",side_effect=[RuntimeError(),None]) as start:
            result=host.change("install","second","first",self.releases)
            self.assertIn("restored",result)
            restore.assert_called_once_with(self.releases["first"],{"id":"safe"})
            for unit in self.units:
                self.assertEqual(unit.read_text(),"ExecStart="+self.releases["first"])
            self.assertEqual([c.args[0] for c in start.call_args_list],list(reversed(list(self.releases.values()))))

    def test_successful_switch(self):
        with patch.object(host,"stop"),patch.object(host,"snapshot"),patch.object(host,"start"):
            self.assertEqual(host.change("install","second","first",self.releases),"completed")
            self.assertEqual(host.previous(),"first")
            for unit in self.units:
                self.assertEqual(unit.read_text(),"ExecStart="+self.releases["second"])

    def test_backup_restore_sessions_and_tamper(self):
        live=self.root/"course.db"
        with closing(sqlite3.connect(live)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE records (value TEXT)")
            db.execute("INSERT INTO records VALUES ('original')")
        with closing(sqlite3.connect(str(live)+".security.db")) as db, db:
            for name in ("sessions","previews"):
                db.execute("CREATE TABLE "+name+" (value TEXT)")
                db.execute("INSERT INTO "+name+" VALUES ('example')")
        def simulate(image,path,restore=False):
            helper=host.COPY.replace("/data/course.db",str(live)).replace("/copy/course.db",str(path/"course.db"))
            subprocess.run([sys.executable,"-I","-B","-c",helper,"restore" if restore else "backup"],check=True)
        with patch.object(host,"copy_database",simulate),patch.object(host.os,"chown"):
            info=host.snapshot("first",self.releases["first"])
            with closing(sqlite3.connect(live)) as db, db:
                db.execute("DELETE FROM records")
            host.restore(self.releases["first"],info)
            with closing(sqlite3.connect(live)) as db, db:
                self.assertEqual(db.execute("SELECT * FROM records").fetchone(),("original",))
            with closing(sqlite3.connect(str(live)+".security.db")) as db, db:
                self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone(),(0,))
            (self.root/info["id"]/"course.db").write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                host.restore(self.releases["first"],info)
