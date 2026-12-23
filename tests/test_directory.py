from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from webjects import Storage
from webjects.course import Course, initialize
from webjects.directory import UniversityDirectory, DirectoryUnavailable, COOKIE


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "course.db"
        self.origin = "https://course.example"
        initialize(self.path, "Example", "prof", ldap=True)
        self.directory = Mock()
        self.directory.verify.return_value = True
        self.course = Course(self.path, self.origin, directory=self.directory)

    def send(self, action, cookie="", origin=None, **data):
        payload = json.dumps(dict(action=action, **data)).encode()
        env = {"REQUEST_METHOD":"POST", "PATH_INFO":"/course", "wsgi.input":BytesIO(payload),
               "CONTENT_LENGTH":str(len(payload)), "CONTENT_TYPE":"application/json",
               "HTTP_ORIGIN":origin or self.origin, "HTTP_HOST":"course.example", "HTTP_COOKIE":cookie,
               "HTTP_X_WEBJECTS_SUBJECT":"prof"}
        result = []
        body = b"".join(self.course(env, lambda status, headers: result.extend([int(status[:3]), dict(headers)])))
        self.assertNotIn(b"test-only password",body)
        return *result, json.loads(body)

    def login(self, name="prof"):
        status, headers, data = self.send("login", username=name, password="test-only password")
        self.assertEqual(status,200)
        self.assertEqual(data["view"]["name"],name.lower())
        value = headers["Set-Cookie"]
        for part in (COOKIE, "Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(part, value)
        return value.split(";")[0]

    def test_login_session_and_expiry(self):
        self.assertEqual(self.send("read")[0],401)
        cookie = self.login("Prof")
        self.assertEqual(self.send("read",cookie)[0],200)
        self.assertEqual(self.send("logout",cookie)[0],200)
        self.assertEqual(self.send("read",cookie)[0],401)
        cookie = self.login()
        with patch("webjects.directory.time.time", return_value=10**14):
            self.assertEqual(self.send("read",cookie)[0],401)
        with Storage(self.path,readonly=True) as db:
            self.assertEqual(set(db.course.users["prof"]), {"role","roles","enabled"})

    def test_revoke(self):
        prof = self.login()
        self.assertEqual(self.send("enroll",prof,username="Student",role="student")[0],200)
        student = self.login("student")
        self.assertEqual(self.send("post",student)[0],403)
        for flag in (False,True):
            self.assertEqual(self.send("access",prof,username="student",enabled=flag)[0],200)
            self.assertEqual(self.send("read",student)[0],401)

    def test_closed_on_errors(self):
        with self.assertRaises(ValueError):
            Course(self.path,self.origin)
        self.assertEqual(self.send("login",username="prof",password="")[0],401)
        self.assertEqual(self.send("login",username="prof",password="test",origin="https://other.example")[0],403)
        self.assertEqual(self.send("login",username="missing",password="test")[0],401)
        self.directory.verify.assert_not_called()
        self.directory.verify.return_value = False
        self.assertEqual(self.send("login",username="prof",password="test")[0],401)
        self.directory.verify.side_effect = DirectoryUnavailable()
        self.assertEqual(self.send("login",username="prof",password="test")[0],503)
        self.assertEqual(self.send("read")[0],401)
        self.assertNotIn("Set-Cookie",self.send("read")[1])
        self.directory.verify.side_effect = None
        for _ in range(3):
            self.assertEqual(self.send("login",username="prof",password="test")[0],401)
        self.course = Course(self.path,self.origin,directory=self.directory)
        self.assertEqual(self.send("login",username="prof",password="test")[0],429)

    def test_adapter_settings_and_cleanup(self):
        class Failure(Exception):
            pass

        class Rejected(Failure):
            pass

        conn = Mock()
        provider = UniversityDirectory.__new__(UniversityDirectory)
        provider.ca_file = "test.pem"
        provider.ldap = SimpleNamespace(initialize=Mock(return_value=conn),VERSION3=3,
            OPT_REFERRALS=0, OPT_NETWORK_TIMEOUT=1, OPT_TIMEOUT=2, OPT_X_TLS_CACERTFILE=3,
            OPT_X_TLS_REQUIRE_CERT=4, OPT_X_TLS_DEMAND=5, OPT_X_TLS_NEWCTX=6,
            INVALID_CREDENTIALS=Rejected, LDAPError=Failure,
            dn=SimpleNamespace(escape_dn_chars=Mock(return_value="sample")))
        self.assertTrue(provider.verify("sample","test-only password"))
        self.assertEqual(conn.set_option.call_args_list[-3:], [((3,"test.pem"),),((4,5),),((6,0),)])
        conn.simple_bind_s.assert_called_once_with("uid=sample,ou=People,o=uoguelph.ca","test-only password")
        conn.simple_bind_s.side_effect = Rejected()
        self.assertFalse(provider.verify("sample","test-only password"))
        conn.simple_bind_s.side_effect = Failure()
        with self.assertRaises(DirectoryUnavailable):
            provider.verify("sample","test-only password")
        self.assertEqual(conn.unbind_s.call_count,3)

    def test_restart_and_nonrenewing_status(self):
        with patch("webjects.directory.time.time", return_value=100000) as clock:
            cookie = self.login()
            self.course = Course(self.path,self.origin,directory=self.directory)
            self.assertNotIn(cookie.split("=")[1].encode(),self.course.sessions.path.read_bytes())
            clock.return_value += 1500
            self.assertEqual(self.send("status",cookie,actor="prof")[2]["clock"]["remaining"],300)
            self.assertEqual(self.send("continue",cookie,actor="prof")[2]["clock"]["remaining"],1800)
            clock.return_value += 1750
            self.assertEqual(self.send("status",cookie,actor="prof")[2]["clock"]["remaining"],50)
            clock.return_value += 50
            self.assertEqual(self.send("read",cookie)[0],401)
            cookie = self.login()
            for i in range(24):
                clock.return_value += 1200
                self.assertEqual(self.send("read",cookie)[0],401 if i==23 else 200)

    def test_offerings_and_roles(self):
        p = self.login()
        def act(action, **data):
            status,_,r = self.send(action,p,**data)
            self.assertEqual(status,200,r)
            return r["view"]
        act("identify",code="CIS*1500",term="F26")
        act("enroll",username="a",roles=["uta","student"])
        act("enroll",username="b",roles=["student"])
        key = act("post",title="A",instructions="Test",due="Friday")["assignments"][0]["id"]
        a,b = self.login("a"),self.login("b")
        self.send("submit",b,id=key,work="hidden")
        self.send("extension",b,id=key,request="private")
        self.assertNotIn("hidden",str(self.send("submit",a,id=key,work="mine")))
        self.assertEqual(self.send("preview",a,username="b")[0],403)
        self.assertEqual(self.send("grade",a,id=key,student="b")[0],403)
        act("roles",username="a",roles=["student","gta"])
        preview = act("preview",username="a")
        self.assertTrue(preview["preview"])
        self.assertNotIn("roster",preview)
        self.assertIn("hidden",str(preview))
        self.assertNotIn("private",str(preview))
        self.assertEqual(self.send("post",p,preview="a")[0],403)
        self.assertEqual(self.send("post",p,actor="a")[0],403)
        self.assertEqual(self.send("grade",a,id=key,student="a")[0],403)
        self.assertEqual(self.send("grade",a,id=key,student="b",version="1",grade="A",feedback="OK")[0],200)
        self.assertEqual(self.send("grade",a,id=key,student="b",version="2",grade="B",feedback="Revision")[0],200)
        self.assertTrue(any(e["action"]=="preview" for e in act("read")["audit"]))
        second = act("create",title="Next",code="CIS*1500",term="W27")["offering"]
        self.assertEqual(self.send("read",a,offering=second)[0],403)
        act("enroll",username="a",roles=["instructor"],offering=second)
        nxt = self.send("read",a,offering=second)[2]["view"]
        self.assertEqual(nxt["assignments"],[])
        self.assertEqual(nxt["roles"],["instructor"])
        self.assertEqual(self.send("create",a,offering=second)[0],403)
        self.assertEqual(self.send("post",a,offering="main")[0],403)
        with Storage(self.path,readonly=True) as db:
            self.assertEqual(db.course.assignments[key].submissions["b"].history[0].grade,"A")
            db.check_integrity()

    def discussion_members(self):
        self.prof = self.login()
        for name, role in (("alice","student"),("bob","student"),("tutor","uta"),("marker","gta")):
            self.assertEqual(self.send("enroll",self.prof,username=name,role=role)[0],200)
            setattr(self,name,self.login(name))

    def ask(self, **changes):
        fields = dict(audience="staff",subject="Topic",category="howTo",message="My own work",assignment="")
        fields.update(changes)
        response = self.send("ask",self.alice,**fields)
        self.assertEqual(response[0],200,response)
        view=response[2]["view"]
        return next(t for t in view["threads"] if t["key"]==view["focusThread"])

    def thread_action(self, who, t, action, code=200, **fields):
        status,_,result=self.send(action,who,thread=t["key"],version=t["version"],**fields)
        self.assertEqual(status,code,result)
        if code==200:
            return next(row for row in result["view"]["threads"] if row["key"]==t["key"])

    def test_private_threads_and_queue(self):
        self.discussion_members()
        t=self.ask(author="bob")
        self.assertEqual(t["author"],"alice")
        root=t["messages"][0]["key"]
        self.assertEqual(self.send("read",self.bob)[2]["view"]["threads"],[])
        self.assertEqual(self.send("preview",self.prof,username="bob")[2]["view"]["threads"],[])
        self.assertEqual(self.send("claim",self.prof,thread=t["key"],version=1)[0],403)
        self.send("read",self.prof)
        for who in (self.bob,self.alice):
            self.thread_action(who,t,"claim",403)
        self.thread_action(self.bob,t,"respond",403,message="attempt",parent=root)
        self.assertEqual(self.send("draft",self.bob,kind="respond",thread=t["key"],fields={"message":"x","parent":root})[0],403)
        claimed=self.thread_action(self.tutor,t,"claim")
        self.thread_action(self.marker,t,"claim",400)
        self.thread_action(self.marker,claimed,"respond",400,message="conflict",parent=root)
        skipped=self.thread_action(self.tutor,claimed,"skip")
        self.assertTrue(skipped["skipped"])
        self.assertFalse(skipped["claimed"])
        t=self.thread_action(self.marker,skipped,"claim")
        t=self.thread_action(self.marker,t,"release")
        t=self.thread_action(self.marker,t,"respond",message="Try it",parent=root,author="bob")
        self.assertEqual(t["state"],"answered")
        self.assertEqual(t["messages"][1]["author"],"marker")
        t=self.thread_action(self.alice,t,"respond",message="And then?",parent=t["messages"][1]["key"])
        self.assertEqual(t["state"],"open")
        self.assertFalse(self.send("read",self.tutor)[2]["view"]["threads"][0]["skipped"])
        t=self.thread_action(self.alice,t,"closeThread")
        self.thread_action(self.marker,t,"respond",400,message="Too late",parent=root)
        self.thread_action(self.tutor,t,"reopenThread",403)
        self.thread_action(self.prof,t,"reopenThread")
        with Storage(self.path,readonly=True) as db:
            db.check_integrity()

    def test_no_public_posts_and_grading(self):
        self.discussion_members()
        assignment=self.send("post",self.prof,title="Lab",instructions="Task",due="Friday")[2]["view"]["assignments"][0]["id"]
        t=self.ask(assignment=assignment)
        root=t["messages"][0]["key"]
        self.thread_action(self.bob,t,"respond",403,message="Same here",parent=root)
        self.assertEqual(self.send("reply",self.alice,id=assignment,message="No public posts")[0],403)
        self.thread_action(self.bob,t,"closeThread",403)
        self.thread_action(self.marker,t,"respond",400,message="test",parent="other")
        for fields in (dict(assignment="bad"),dict(audience="course"),dict(category="grading",audience="staff"),dict(audience="all")):
            data=dict(assignment="",category="other",audience="staff",subject="x",message="y")
            self.assertEqual(self.send("ask",self.alice,**(data|fields))[0],400)
        grade=self.ask(category="grading",audience="instructors",message="My mark")
        for who in (self.tutor,self.marker,self.bob):
            self.assertNotIn("My mark",str(self.send("read",who)))
            self.thread_action(who,grade,"claim",403)
        self.assertIn("My mark",str(self.send("read",self.prof)))
        second=self.send("create",self.prof,title="Next",code="CIS*1500",term="S27")[2]["view"]["offering"]
        self.assertEqual(self.send("claim",self.prof,offering=second,thread=t["key"],version=t["version"])[0],403)

    def test_one_pending_question_per_topic(self):
        self.discussion_members()
        first=self.ask()
        root=first["messages"][0]["key"]
        for audience in ("staff","instructors"):
            self.assertEqual(self.send("ask",self.alice,subject="Different subject",assignment="",
                category="howTo",audience=audience,message="Duplicate")[0],400)
        self.thread_action(self.alice,first,"respond",400,parent=root,message="Duplicate")
        self.thread_action(self.tutor,first,"revise",403,subject="Changed",message="Changed")
        other=self.ask(category="debugging")
        skipped=self.thread_action(self.tutor,first,"skip")
        claimed=self.thread_action(self.marker,skipped,"claim")
        fields=dict(subject="Latest",message="Only the current question")
        rev=self.send("draft",self.alice,kind="revise",thread=first["key"],fields=fields)[2]["revision"]
        updated=self.thread_action(self.alice,claimed,"revise",revision=rev,**fields)
        self.assertEqual(len(updated["messages"]),1)
        self.assertEqual(updated["messages"][0]["key"],root)
        self.assertGreater(updated["updated"],other["updated"])
        self.thread_action(self.marker,claimed,"respond",400,message="Out of date",parent=root)
        view=self.send("read",self.tutor)[2]["view"]["threads"]
        self.assertEqual(view[0]["claimed"],"marker")
        self.assertFalse(view[0]["skipped"])
        self.assertNotIn("My own work",str(view[0]))
        answered=self.thread_action(self.marker,updated,"respond",message="Answer",parent=root)
        self.thread_action(self.alice,answered,"revise",400,**fields)
        follow=self.thread_action(self.alice,answered,"respond",parent=root,message="Next")
        revised=self.thread_action(self.alice,follow,"revise",**fields)
        self.assertEqual([m["message"] for m in revised["messages"]],[fields["message"],"Answer",fields["message"]])
        closed=self.thread_action(self.alice,revised,"closeThread")
        alternate=self.ask(audience="instructors")
        self.thread_action(self.alice,closed,"reopenThread",400)
        self.assertNotIn(alternate["key"],str(self.send("read",self.tutor)))
        self.thread_action(self.alice,alternate,"closeThread")
        self.thread_action(self.alice,closed,"reopenThread")

    def test_question_drafts_and_claim_expiry(self):
        self.discussion_members()
        fields=dict(subject="Subject",message="Secret draft",assignment="",category="other",audience="staff")
        rev=self.send("draft",self.alice,kind="ask",fields=fields)[2]["revision"]
        self.assertNotIn("Secret draft",str(self.send("read",self.prof)))
        self.assertEqual(self.send("ask",self.alice,**fields)[0],400)
        t=self.ask(**fields,revision=rev)
        t=self.thread_action(self.tutor,t,"claim")
        parent=t["messages"][0]["key"]
        reply=dict(message="Response draft",parent=parent)
        rev=self.send("draft",self.tutor,kind="respond",thread=t["key"],fields=reply)[2]["revision"]
        self.assertNotIn("Response draft",str(self.send("read",self.alice)))
        with patch("webjects.discussions.time.time",return_value=__import__("time").time()+905):
            t=self.thread_action(self.marker,t,"claim")
            self.assertEqual(t["claimed"],"marker")
        self.send("roles",self.prof,username="tutor",roles=["student"])
        self.assertEqual(self.send("read",self.tutor)[2]["view"]["drafts"],{})
        self.thread_action(self.tutor,t,"respond",403,revision=rev,**reply)

    def support_setup(self):
        self.discussion_members()
        self.assignment=self.send("post",self.prof,title="Lab 1",instructions="Task",due="2030-03-03T12:00")[2]["view"]["assignments"][0]["id"]
        self.ext=dict(id=self.assignment,kindOfRequest="extension",student="alice",version=0)
        self.reason=dict(request="Schedule conflict",proposed="2030-03-04T12:00")
        self.grant=dict(outcome="approved",decision="Revised due date",deadline="2030-03-05T12:00")
        self.special=dict(id="",kindOfRequest="consideration",student="alice",version=0)

    def support_action(self,action,who,target,fields,status=200):
        code,_,result=self.send(action,who,**target,**fields)
        self.assertEqual(code,status,result)
        if status==200:
            return result["view"]

    def test_extension_review_and_privacy(self):
        self.support_setup()
        act=self.support_action
        for date in ("2030-02-30T12:00","2030-03-02T12:00","Monday",""):
            act("requestSupport",self.alice,self.ext,dict(self.reason,proposed=date),400)
        act("requestSupport",self.bob,self.ext,self.reason,403)
        act("requestSupport",self.alice,self.ext,self.reason)
        act("requestSupport",self.alice,self.ext,self.reason,400)
        pending=dict(self.ext,version=1)
        for viewer in (self.bob,self.marker,self.tutor):
            self.assertNotIn("Schedule conflict",str(self.send("read",viewer)))
            act("reviewSupport",viewer,pending,self.grant,403)
        act("reviewSupport",self.prof,pending,dict(self.grant,deadline=""),400)
        self.assertEqual(self.send("decide",self.prof,id=self.assignment,student="alice",decision="bypass")[0],400)
        view=act("reviewSupport",self.prof,pending,self.grant)
        self.assertNotIn("Schedule conflict",str(view["audit"]))
        act("reviewSupport",self.prof,pending,self.grant,400)
        self.course=Course(self.path,self.origin,directory=self.directory)
        a=self.send("read",self.alice)[2]["view"]["assignments"][0]
        self.assertEqual(a["personalDue"],self.grant["deadline"])
        self.assertEqual(a["due"],"2030-03-03T12:00")
        self.assertNotIn(self.grant["deadline"],str(self.send("read",self.bob)))
        act("requestSupport",self.alice,dict(self.ext,version=2),dict(self.reason,proposed="2030-03-06T12:00"))
        act("reviewSupport",self.prof,dict(self.ext,version=3),dict(outcome="declined",decision="Keep the prior date"))
        self.assertEqual(self.send("read",self.alice)[2]["view"]["assignments"][0]["personalDue"],self.grant["deadline"])

    def test_special_consideration_history(self):
        self.support_setup()
        act=self.support_action
        act("requestSupport",self.alice,self.special,dict(request="Alternate sitting"))
        act("requestSupport",self.alice,dict(self.special,id=self.assignment),dict(request="Alternate format"))
        act("reviewSupport",self.prof,dict(self.special,version=1),self.grant,400)
        act("reviewSupport",self.prof,dict(self.special,version=1),dict(outcome="clarify",decision="Which day?"))
        act("requestSupport",self.alice,dict(self.special,version=2),dict(request="Tuesday"))
        act("reviewSupport",self.prof,dict(self.special,version=3),dict(outcome="approved",decision="Tuesday confirmed"))
        act("withdrawSupport",self.alice,dict(self.special,version=4),{},400)
        v=act("withdrawSupport",self.alice,dict(self.special,id=self.assignment,version=1),{})
        self.assertEqual([e["status"] for e in v["support"][0]["events"]],["pending","clarify","pending","approved"])
        self.assertEqual(v["support"][1]["status"],"withdrawn")
        self.assertFalse(v["assignments"][0]["personalDue"])
        for viewer in (self.marker,self.tutor,self.bob):
            self.assertEqual(self.send("read",viewer)[2]["view"]["support"],[])
        with Storage(self.path,readonly=True) as db:
            db.check_integrity()

    def test_request_drafts_preview_and_roles(self):
        self.support_setup()
        draft=dict(kind="requestSupport",fields=self.reason,**self.ext)
        revision=self.send("draft",self.alice,**draft)[2]["revision"]
        self.assertNotIn("Schedule conflict",str(self.send("preview",self.prof,username="alice")))
        self.support_action("requestSupport",self.alice,self.ext,dict(self.reason,revision=revision))
        self.support_action("reviewSupport",self.prof,dict(self.ext,version=1),self.grant,403)
        self.send("read",self.prof)
        self.send("roles",self.prof,username="alice",roles=["student","instructor"])
        self.support_action("reviewSupport",self.alice,dict(self.ext,version=1),self.grant,403)
        self.send("create",self.prof,title="Another term",code="CIS*1500",term="W30")
        self.assertEqual(self.send("requestSupport",self.alice,offering="not-an-offering",**self.special,request="Test")[0],403)

    def test_legacy_request_upgrade(self):
        self.support_setup()
        self.send("extension",self.alice,id=self.assignment,request="Earlier request")
        with Storage(self.path,readonly=True) as db:
            oid=db.course.assignments[self.assignment].requests["alice"]._id
        result=self.support_action("reviewSupport",self.prof,self.ext,self.grant)
        self.assertEqual(result["support"][0]["events"][0]["message"],"Earlier request")
        with Storage(self.path,readonly=True) as db:
            self.assertEqual(oid,db.course.assignments[self.assignment].requests["alice"]._id)
            db.check_integrity()

    def test_manage_offering(self):
        p = self.login()
        result = self.send("create",p,code="cis*1500",term="w27",title="Python",instructor="Teacher")[2]["view"]
        key = result["offering"]
        self.assertEqual(result["founder"],"prof")
        self.assertEqual(len(result["roster"]),2)
        t = self.login("teacher")
        self.assertEqual(self.send("roles",t,offering=key,username="prof",roles=["student"])[0],403)
        self.assertEqual(self.send("reviewRoster",t,offering=key,csv="")[0],403)
        self.assertEqual(self.send("settings",t,offering=key,title="Revised",contact="Pat",contactEmail="pat@uoguelph.ca")[0],200)
        self.assertEqual(self.send("settings",p,offering=key,title="stale",adminVersion=result["adminVersion"])[0],400)
        self.assertEqual(self.send("settings",p,offering=key,title="bad",contactEmail="invalid")[0],400)
        self.assertEqual(self.send("login",username="pat",password="test-only password")[0],401)
        self.assertEqual(self.send("create",p,code="CIS*1500",term="W27",title="duplicate")[0],400)
        self.assertEqual(self.send("create",p,code="CIS*1500",term="S27",title="next",instructor="p@bad")[0],400)
        with Storage(self.path,readonly=True) as db:
            self.assertEqual(len(db.offerings),1)
            self.assertEqual(db.offerings[key].title,"Revised")
            self.assertEqual(db.course.title,"Example")

    def test_classlist_review(self):
        p = self.login()
        csv = ("\ufeffStudent ID,Last Name,First Name,Section,Course,Term,Program,Level,E-mail,Rev\r\n"
               '00001,"Doe, Jr.",Anne,01,CIS*1500,F26,BSC,1,ANNE@uoguelph.ca,2\r\n'
               "00002,Bee,Bob,02,CIS*1500,F26,BSC,1,bob@uoguelph.ca,1\r\n")
        def review(source):
            return self.send("reviewRoster",p,csv=source)
        self.assertEqual(review(csv)[0],400)
        self.send("identify",p,code="CIS*1500",term="F26")
        for bad in ("", csv.replace("F26","F27"),csv.replace("CIS*1500","CIS*2000"),
                    csv.replace("00002","00001"),csv.replace("bob@","anne@"),
                    csv.replace("uoguelph.ca","another.ca"),csv.replace("Section","Other")):
            self.assertEqual(review(bad)[0],400)
        r = review(csv)[2]["plan"]
        self.assertEqual(len(self.send("read",p)[2]["view"]["roster"]),1)
        self.assertEqual(self.send("importRoster",p,csv=csv.replace("Anne","Ada"),revision=r["revision"])[0],400)
        self.send("enroll",p,username="bob",roles=["student","uta"])
        self.assertEqual(self.send("importRoster",p,csv=csv,revision=r["revision"])[0],400)
        r = review(csv)[2]["plan"]
        self.assertEqual([v["status"] for v in r["rows"]],["Add","Update profile"])
        v=self.send("importRoster",p,csv=csv,revision=r["revision"])[2]["view"]
        self.assertEqual(len(v["roster"]),3)
        self.assertEqual(v["audit"][0]["action"],"importRoster")
        a=self.login("anne")
        for action in ("reviewRoster","importRoster","settings","roles","access"):
            self.assertEqual(self.send(action,a,csv=csv)[0],403)
        self.assertNotIn("00002",str(self.send("read",a)))
        self.assertEqual(review(csv.replace("00001","00003"))[0],400)
        self.assertEqual(review(csv.replace("ANNE@","chris@"))[0],400)
        self.send("access",p,username="anne",enabled=False)
        csv=csv.replace("Anne","Changed").replace("Bob","Robert")
        r=review(csv)[2]["plan"]
        self.assertEqual(r["rows"][0]["status"],"Skip disabled")
        self.assertEqual(self.send("importRoster",p,csv=csv,revision=r["revision"])[0],200)
        with Storage(self.path,readonly=True) as db:
            self.assertEqual(db.course.users["anne"].studentID,"00001")
            self.assertEqual(db.course.users["anne"].firstName,"Anne")
            self.assertFalse(db.course.users["anne"].enabled)
            self.assertEqual(db.course.users["bob"].firstName,"Robert")
            self.assertEqual(list(db.course.users["bob"].roles),["student","uta"])
            db.check_integrity()

    def test_budget_persists(self):
        self.course = Course(self.path,self.origin,directory=self.directory,budget=1)
        cookie = self.login()
        self.send("enroll",cookie,username="other",role="student")
        self.course = Course(self.path,self.origin,directory=self.directory,budget=1)
        self.assertEqual(self.send("login",username="other",password="test")[0],429)
        self.assertEqual(self.directory.verify.call_count,1)

    def test_legacy_roster_and_private_events(self):
        with Storage(self.path) as db, db.transaction():
            del db.course.users["prof"]["roles"]
            del db.course["founder"]
        cookie = self.login()
        view = self.send("read",cookie)[2]["view"]
        self.assertEqual(view["roles"],["instructor"])
        self.assertFalse(view["manager"])
        self.send("logout",cookie)
        with self.course.sessions.store() as db:
            self.assertEqual(db.execute("SELECT name,outcome FROM events ORDER BY rowid").fetchall(),
                             [("prof","login"),("prof","logout")])
        self.course = Course(self.path,self.origin,directory=self.directory)
        self.assertEqual(self.send("read",cookie)[0],401)

    def test_parallel_bind_does_not_lock_course(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        cookie = self.login()
        started, finish = Event(), Event()
        def verify(name, password):
            started.set()
            return finish.wait(5)
        self.directory.verify.side_effect = verify
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(self.send,"login",username="prof",password="test")
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.send("read",cookie)[0],200)
                self.assertFalse(waiting.done())
            finally:
                finish.set()
            self.assertEqual(waiting.result()[0],200)

    def test_private_drafts(self):
        prof = self.login()
        self.send("enroll",prof,username="alice",role="student")
        self.send("enroll",prof,username="bob",role="student")
        key = self.send("post",prof,title="One",instructions="Write",due="Friday")[2]["view"]["assignments"][0]["id"]
        alice = self.login("alice")
        bob = self.login("bob")
        draft = dict(id=key,kind="submit",fields={"work":"unpublished"})
        self.assertEqual(self.send("draft",alice,**dict(draft,kind="grade"))[0],403)
        saved = self.send("draft",alice,**draft)[2]["revision"]
        self.assertEqual(self.send("draft",alice,**draft)[0],400)
        self.assertEqual(self.send("submit",alice,id=key,work="stale")[0],400)
        self.assertNotIn("unpublished",str(self.send("read",bob)))
        self.assertNotIn("unpublished",str(self.send("read",prof)))
        self.assertNotIn("unpublished",str(self.send("preview",prof,username="alice")))
        self.send("logout",alice)
        self.course = Course(self.path,self.origin,directory=self.directory)
        alice = self.login("alice")
        self.assertIn("unpublished",str(self.send("read",alice)))
        self.assertEqual(self.send("submit",alice,id=key,revision=saved,work=" ")[0],400)
        self.assertIn("unpublished",str(self.send("read",alice)))
        self.assertEqual(self.send("submit",alice,id=key,revision=saved,work="final")[0],200)
        self.assertNotIn("unpublished",str(self.send("read",alice)))
        self.assertEqual(self.send("draft",alice,**draft)[0],400)
        for kind,field in (("reply","message"),("extension","request")):
            draft = dict(id=key,kind=kind,fields={field:"private"})
            rev = self.send("draft",alice,**draft)[2]["revision"]
            self.assertNotIn("private",str(self.send("preview",prof,username="alice")))
            self.assertEqual(self.send("draft",alice,**draft,discard=True,revision=rev)[0],200)
        self.assertEqual(self.send("read",alice)[2]["view"]["drafts"],{})

    def test_image_developer_group(self):
        from webjects.developer import membership
        self.course = Course(self.path,self.origin,directory=self.directory,workspaces=self.path.parent)
        prof = self.login()
        self.assertNotIn("developer",self.send("read",prof)[2]["view"])
        self.assertEqual(self.send("develop",prof,actor="example")[0],403)
        self.assertEqual(self.send("live",prof,path=[])[0],403)
        self.assertEqual(self.send("live",path=[])[0],401)
        self.assertEqual(self.send("enroll",prof,username="example",roles=["developer"])[0],400)
        membership(self.path,"example",True)
        dev=self.login("example")
        self.assertTrue(self.send("read",dev)[2]["view"]["developer"])
        self.assertEqual(self.send("post",dev)[0],403)
        self.assertEqual(self.send("live",dev,path=["course","users"])[0],403)
        self.assertEqual(self.send("live",dev,path=["course","title"])[2]["view"]["text"],"Example")
        self.assertEqual(self.send("live",dev,path=["developers"])[2]["view"]["rows"][0]["key"],"example")
        with patch("webjects.developer.interact",return_value={"view":{}}) as worker:
            self.assertEqual(self.send("develop",dev,message=None)[0],200)
            worker.assert_called_once_with(self.path.parent,"example",None)
            membership(self.path,"example",False)
            self.assertEqual(self.send("develop",dev)[0],403)
            self.assertEqual(worker.call_count,1)
        self.assertEqual(self.send("enroll",prof,username="student",role="student")[0],200)
        membership(self.path,"prof",True)
        self.assertEqual(self.send("preview",prof,username="student")[0],200)
        self.assertEqual(self.send("live",prof,path=[])[0],403)
        self.assertEqual(self.send("read",prof)[0],200)
        self.assertEqual(self.send("live",prof,path=[])[0],200)

    def test_server_admin_is_separate_and_revocable(self):
        from webjects import developer,welcome
        self.course = Course(self.path,self.origin,directory=self.directory,workspaces=self.path.parent)
        developer.membership(self.path,"prof",True)
        with Storage(self.path) as db,db.transaction():
            welcome.grant(db,"prof")
        cookie=self.login()
        self.send("enroll",cookie,username="alice",role="student")
        def panel(actor="prof"):
            return self.send("serverAdmin",cookie,actor=actor,operation={"action":"status"})[0]
        with patch("webjects.administration.request",return_value={"release":"test"}) as service:
            self.assertEqual(panel(),403)
            with Storage(self.path) as db,db.transaction():
                developer.set_administrator(db,"prof",True)
            self.assertEqual(panel("alice"),403)
            self.assertEqual(self.send("preview",cookie,username="alice")[0],200)
            self.assertEqual(panel(),403)
            self.send("read",cookie)
            self.assertEqual(panel(),200)
            developer.membership(self.path,"prof",False)
            developer.membership(self.path,"prof",True)
            self.assertEqual(panel(),403)
            service.assert_called_once()
