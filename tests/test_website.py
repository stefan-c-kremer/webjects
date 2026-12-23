from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from webjects import Storage
from webjects.auth import Owner
from webjects.course import Course, initialize, gateway
from webjects.image import BOOTSTRAP, connect
from webjects.portable import import_image, export_image
from webjects.runtime import handle
from webjects.website import Website, archive, build, load
from webjects.upgrades import upgrade


def request(app, path, method="GET", data=None, **kw):
    status = []
    raw = json.dumps(data).encode()
    env = {"REQUEST_METHOD":method, "PATH_INFO":path, "wsgi.input":BytesIO(raw),
           "CONTENT_LENGTH":str(len(raw)), "CONTENT_TYPE":"application/json", **kw}
    result = app(env, lambda code, headers: status.append(code))
    return int(status[0][:3]), b"".join(result)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_welcome(self):
        from webjects import welcome, developer
        path = self.root / "live.db"
        initialize(path,"Course","example",ldap=True)
        developer.membership(path,"example",True)
        with Storage(path) as db, db.transaction():
            welcome.initialize(db)
            data = dict(revision=1,draft=dict(heading="Hello",message="First"))
            with self.assertRaises(PermissionError):
                welcome.publish(db,"example",data)
            welcome.grant(db,"example")
            for invalid in ("", "x"*121, "a\nb"):
                with self.assertRaises(ValueError):
                    welcome.publish(db,"example",dict(revision=1,draft=dict(heading=invalid,message="")))
            welcome.publish(db,"example",data)
            with self.assertRaises(ValueError):
                welcome.publish(db,"example",data)
        with Storage(path) as db, db.transaction():
            welcome.initialize(db)
            self.assertEqual(db.application.welcomePage.heading,"Hello")
            restored = welcome.publish(db,"example",dict(revision=2,restore=1))
            self.assertEqual(restored["history"][0]["revision"],3)
            self.assertEqual(db.application.welcomePage.heading,"Helpdesk")
        developer.membership(path,"example",False)
        with Storage(path,readonly=True) as db:
            self.assertFalse(welcome.publisher(db,"example"))

    def test_content_migration(self):
        from webjects import welcome, developer
        path = self.root / "course.db"
        initialize(path,"Example","example",ldap=True)
        developer.membership(path,"example",True)
        with Storage(path) as db, db.transaction():
            db.application = db.Object()
            page = welcome.ensure(db,"Published heading")
            page.history = db.List()
            welcome.record(db,page,"example","welcomePage")
            identity = page._id
            welcome.initialize(db)
            welcome.grant(db,"example")
            with self.assertRaises(ValueError):
                welcome.review(db,"example","security")
            draft = dict(summary="Short",heading="Details",message="Body")
            for invalid in (dict(draft,summary=" "),dict(draft,heading=""),dict(draft,message=""),dict(draft,extra="x")):
                with self.assertRaises(ValueError):
                    welcome.publish(db,"example",dict(revision=1,draft=invalid),"cookieDisclosure")
            data = dict(revision=1,draft=draft)
            with self.assertRaises(PermissionError):
                welcome.publish(db,"student",data,"cookieDisclosure")
            welcome.publish(db,"example",data,"cookieDisclosure")
            with self.assertRaises(ValueError):
                welcome.publish(db,"example",data,"cookieDisclosure")
        with Storage(path) as db, db.transaction():
            welcome.initialize(db)
            self.assertEqual(db.application.welcomePage._id,identity)
            self.assertEqual(db.application.welcomePage.heading,"Published heading")
            self.assertEqual(len(db.application.welcomePage.history),1)
            self.assertEqual(len(db.application.cookieDisclosure.history),2)
            self.assertEqual(db.application.cookieDisclosure.summary,"Short")

    def test_welcome_upgrade(self):
        path = import_image(self.root/"work", BOOTSTRAP.parent/"boot-003")
        with connect(path) as db, db.transaction():
            db.application.example = 123
        upgrade(path,"boot-004")
        with connect(path) as db:
            self.assertEqual(db.application.welcomePage.heading,"Welcome")
            self.assertEqual(db.application.example,123)
            db.application.welcomePage.heading = "Preserved"
        upgrade(path,"boot-005")
        with connect(path) as db:
            self.assertEqual(db.application.welcomePage.heading,"Preserved")
            self.assertIn("session cookie", db.application.cookieDisclosure.summary)

        upgrade(path,"boot-006")
        with connect(path) as db:
            self.assertEqual(db.application.welcomePage.heading,"Preserved")
            self.assertEqual(db.application.example,123)
            self.assertIn("Server Administration",db.browser.html)
            db.check_integrity()

    def test_publisher(self):
        path = import_image(self.root/"work", BOOTSTRAP.parent/"boot-002")
        owner = Owner(path)
        _, session = owner.setup("owner","disposable password for site")
        identity = owner.sessions[session][1:]
        upgrade(path, "boot-003")

        def command(action, **kw):
            return handle(path, dict(website=dict(action=action, **kw)), identity)

        with self.assertRaises(PermissionError):
            handle(path, dict(website=dict(action="read")))
        original = command("read")
        with connect(path) as db:
            home = db.application.website.pages["home"]._id
        first = command("save", name="Studio", page=dict(slug="home",title="Home",body="<script>hello</script>"),
                        revision=original["revision"])
        draft = dict(slug="about",title="About",body="never-publish-this",included=False)
        second = command("save", name="Studio", page=draft, new=True, revision=first["revision"])
        with self.assertRaises(ValueError):
            command("save", name="Studio", page=draft, revision=first["revision"])
        files = build(command("release", revision=second["revision"]))
        self.assertEqual(set(files), {"index.html","style.css"})
        self.assertIn(b"&lt;script&gt;", files["index.html"])
        self.assertNotIn(b"never-publish-this", b"".join(files.values()))
        saved = command("save", name="Studio", page=dict(draft,included=True), revision=second["revision"])
        files = build(command("release", revision=saved["revision"]))
        release = self.root/"site.zip"
        release.write_bytes(archive(files))
        app = Website(load(release))
        self.assertEqual(request(app, "/about/")[0], 200)
        self.assertEqual(request(app, "/", "HEAD"), (200,b""))
        self.assertEqual(request(app, "/", "POST")[0], 405)
        for private in ("/desktop","/setup","/event","/export","/accounts","/course","/desktop.db"):
            self.assertEqual(request(app,private)[0],404)
        export_image(path,self.root/"portable")
        copy = import_image(self.root/"copy",self.root/"portable")
        with connect(copy) as db:
            self.assertEqual(db.application.website.pages["home"]._id,home)
        with ZipFile(release,"a") as z:
            z.writestr("desktop.db",b"test")
        with self.assertRaises(ValueError):
            load(release)

    def test_course(self):
        path = self.root/"course.db"
        initialize(path, "Programming", "teacher")
        app = Course(path,"https://localhost:8443")
        with self.assertRaises(ValueError):
            Course(path,app.origin,demo=True)

        def call(identity, action, **data):
            return app.request(dict(action=action, **data),identity)

        teacher, sam, ann, ta = "teacher", "sam", "ann", "ta"
        with self.assertRaises(PermissionError):
            call("not-enrolled", "read")
        for name,role in ((sam,"student"),(ann,"student"),(ta,"ta")):
            call(teacher, "enroll",username=name,role=role)
        with self.assertRaises(PermissionError):
            call(sam,"login")
        assignment = call(teacher,"post",title="One",instructions="Write",due="Friday")["view"]["assignments"][0]
        key = assignment["id"]
        call(sam,"submit",id=key,student="ann",work="private submission")
        call(sam,"extension",id=key,request="private request")
        with self.assertRaises(PermissionError):
            call(ann,"reply",id=key,message="shared question")
        # Simulate a pre-upgrade assignment with a formerly shared post.
        with Storage(path) as db, db.transaction():
            entry = db.Object()
            entry.author, entry.date, entry.message = ann, "2026-12-01", "Archived post"
            db.course.assignments[key].discussion.append(entry)
        for viewer in (sam,ta):
            self.assertNotIn("Archived post",str(call(viewer,"read")))
        for viewer in (teacher,ann):
            self.assertIn("Archived post",str(call(viewer,"read")))
        call(ann,"ask",assignment=key,subject="Input",category="other",audience="staff",message="staff question")
        with self.assertRaises(ValueError):
            call(sam,"submit",id=key,work="overwrite")
        for session, action in ((sam,"grade"),(ta,"decide"),(ta,"enroll"),(ann,"post")):
            with self.assertRaises(PermissionError):
                call(session,action,id=key)
        self.assertNotIn("private request",str(call(ta,"read")))
        self.assertIn("private request",str(call(teacher,"read")))
        call(teacher,"decide",id=key,student="sam",decision="Monday")
        grade = dict(id=key,student="sam",version="1",grade="A",feedback="private feedback")
        call(ta,"grade",**grade)
        with self.assertRaises(ValueError):
            call(teacher,"grade",**grade)
        own = str(call(sam,"read"))
        other = str(call(ann,"read"))
        for item in ("private submission","private feedback","private request","Monday"):
            self.assertIn(item,own)
            self.assertNotIn(item,other)
        self.assertNotIn("staff question",own)
        self.assertIn("staff question",str(call(ta,"read")))
        self.assertNotIn("verifier",own)
        call(teacher,"access",username=sam,enabled=False)
        with self.assertRaises(PermissionError):
            call(sam,"read")
        call(teacher,"access",username=sam,enabled=True)
        app = Course(path,app.origin)
        self.assertIn("private feedback",str(call(sam,"read")))
        headers = dict(HTTP_HOST="localhost:8443", HTTP_ORIGIN=app.origin)
        self.assertEqual(request(app,"/course","POST",dict(action="read"),**headers)[0],403)
        self.assertEqual(request(gateway(app),"/course","POST",dict(action="read"),**headers)[0],403)
        headers["HTTP_X_WEBJECTS_SUBJECT"] = "sam"
        self.assertEqual(request(gateway(app),"/course","POST",dict(action="read"),**headers)[0],200)
        self.assertEqual(request(app,"/course","POST",dict(action="read"),**headers)[0],403)
        headers["HTTP_ORIGIN"] = "https://wrong.example"
        self.assertEqual(request(app,"/course","POST",dict(action="read"),**headers)[0],403)
        for path in ("/event","/accounts","/export","/setup","/desktop"):
            self.assertEqual(request(app,path,**headers)[0],404)
