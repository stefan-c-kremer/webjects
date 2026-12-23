"""Private course offerings and term-specific rosters, independent of the desktop."""
from datetime import datetime, timezone
import json
from html import escape
from pathlib import Path
import re
import secrets
from threading import RLock, BoundedSemaphore

from . import Storage, developer, welcome, classlist, discussions, consideration
from .directory import (CourseSessions, DirectoryUnavailable, SYSTEM_CA, TryLater,
                        UID, UniversityDirectory)

ROLES = ("student", "uta", "gta", "ta", "instructor")
PERMISSIONS = {
    "student": {"submit", "extension"},
    "uta": set(),
    "gta": {"grade"},
    "ta": {"grade"},
    "instructor": {"enroll", "access", "roles", "post", "grade", "decide", "preview", "identify"},
}


def roles(user):
    return list(user.roles) if "roles" in user else [user.role]


def set_roles(db, user, values):
    if not isinstance(values, list) or not values or any(r not in ROLES for r in values):
        raise ValueError("Select at least one course role.")
    selected = [r for r in ROLES if r in values]
    user.role = selected[-1]  # Compatibility with single-role records.
    user.roles = db.List()
    for r in selected:
        user.roles.append(r)


def offerings(db):
    result = {"main": db.course}
    if "offerings" in db:
        result.update(db.offerings)
    return result


def active(course, name):
    return bool(name and name in course.users and course.users[name].enabled is True)


def describe(course, key):
    return dict(key=key, title=course.title, code=course.get("code",""), term=course.get("term",""))


def audit(db, course, actor, data):
    if "audit" not in course:
        course.audit = db.List()
    entry = db.Object()
    entry.actor, entry.action, entry.date = actor, data["action"], now()
    entry.target = ""
    if entry.action in ("create","identify","settings"):
        entry.target = " ".join(filter(None,[course.get("code"),course.get("term"),course.title]))
        if entry.action=="create" and data.get("instructor"):
            entry.target += " · instructor " + data["instructor"]
    if entry.action=="importRoster":
        entry.target = data["summary"]
    if entry.action in ("roles","access","enroll","preview"):
        entry.target = data["username"]
    if entry.action in ("grade","decide","reviewSupport"):
        entry.target = data["student"]
    if entry.action in ("roles", "enroll"):
        entry.target += " · " + ", ".join(roles(course.users[entry.target]))
    if entry.action == "access":
        entry.target += " · " + ("enabled" if data["enabled"] else "disabled")
    if entry.action in ("grade", "decide", "reviewSupport"):
        entry.target += " · " + data["id"]
    course.audit.append(entry)



def now(precision="seconds"):
    return datetime.now(timezone.utc).isoformat(timespec=precision)


def text(data, key, maximum=12000):
    value = data.get(key)
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise ValueError(f"Enter {key} using 1 to {maximum} characters.")
    return value.strip()


def account(db, course, name, values):
    if type(name) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,127}", name):
        raise ValueError("Enter the exact university account identifier.")
    if course.mode == "university-ldap":
        name = name.lower()
        if not UID.fullmatch(name):
            raise ValueError("Use the Central Login username without an email domain.")
    if name in course.users:
        raise ValueError("Choose an unenrolled identity and a course role.")
    user = course.users[name] = db.Object()
    set_roles(db, user, values if isinstance(values,list) else [values])
    user.enabled = True
    return name


def initialize(path, title, name, *, demo=False, ldap=False):
    with Storage(path) as db, db.transaction():
        if len(db):
            raise ValueError("Already initialized. Choose the existing course instead.")
        course = db.course = db.Object()
        course.mode = "demo" if demo else "university-ldap" if ldap else "university-sso"
        course.title = text({"title": title}, "title", 100)
        course.users = db.Dict()
        course.assignments = db.Dict()
        course.installation = secrets.token_hex(16)
        course.founder = account(db, course, name, "instructor")
        if demo:
            account(db, course, "sample-ta", "ta")
            account(db, course, "sample-student", "student")
            account(db, course, "other-student", "student")
        db.check_integrity()


def visible(course, name):
    """Return a new view made only of fields this particular user may see."""
    user = course.users[name]
    result = dict(title=course.title, name=name, role=user.role, demo=course.mode == "demo", ldap=course.mode == "university-ldap")
    result["roles"] = roles(user)
    result["contact"] = course.get("contact","")
    result["contactEmail"] = course.get("contactEmail","")
    staff = bool({"gta","ta","instructor"}.intersection(roles(user)))
    instructor = "instructor" in roles(user)
    if instructor:
        result["adminVersion"] = course.get("adminVersion",0)
        result["roster"] = sorted((dict(name=n, roles=roles(u), enabled=u.enabled, **classlist.profile(u))
                                    for n in course.users for u in [course.users[n]]),
                                   key=lambda r: ((r["lastName"] or r["name"]).casefold(),r["firstName"],r["name"]))
        events = course.get("audit", ())
        result["audit"] = [dict(events[i]) for i in range(len(events)-1, max(-1,len(events)-31), -1)]
    result["threads"] = discussions.view(course,name,result["roles"])
    result["support"] = consideration.visible(course,name,instructor,"")
    result["assignments"] = []
    for key in reversed(list(course.assignments)):
        a = course.assignments[key]
        submissions = []
        for student in a.submissions if staff else [name]:
            if student not in a.submissions:
                continue
            s = a.submissions[student]
            submissions.append(dict(student=student, work=s.work, submitted=s.submitted,
                                    grade=s.grade, feedback=s.feedback, version=s.version))
        requests = consideration.visible(a,name,instructor,key)
        result["support"].extend(requests)
        own_due = next((r["approved"] for r in requests if r["student"]==name and r["approved"]), "")
        discussion = [dict(author=p.author, message=p.message, date=p.date) for p in a.discussion if instructor or p.author==name]
        result["assignments"].append(dict(id=key, title=a.title, instructions=a.instructions,
                                          due=a.due, submissions=submissions,
                                          personalDue=own_due, discussion=discussion))
    return result


DRAFT_FIELDS = {
    **discussions.DRAFTS,
    **consideration.DRAFTS,
    "post": {"title":120, "instructions":12000, "due":120},
    "submit": {"work":50000},
    "extension": {"request":1000},
    "reply": {"message":4000},
    "grade": {"grade":50, "feedback":12000},
    "decide": {"decision":1000},
}


def draft_key(course, actor, action, data):
    """Construct the same form identifier on save, restore and final submission."""
    if action in consideration.DRAFTS:
        identity = consideration.target(course,actor,roles(course.users[actor]),action,data)[-1]
        return json.dumps([action,identity],separators=(",",":"))
    if action in discussions.DRAFTS:
        if action=="ask":
            return json.dumps([action,{}],separators=(",",":"))
        thread = data.get("thread")
        target = discussions.lookup(course,actor,roles(course.users[actor]),thread)
        if action=="revise" and target.author!=actor:
            raise PermissionError()
        return json.dumps([action,dict(thread=thread)],separators=(",",":"))
    if action not in DRAFT_FIELDS or action!="reply" and not any(action in PERMISSIONS[r] for r in roles(course.users[actor])):
        raise PermissionError()
    extra = {}
    if action != "post":
        key = extra["id"] = text(data, "id", 24)
        if key not in course.assignments:
            raise ValueError("Assignment unavailable.")
        assignment = course.assignments[key]
        if action == "submit" and actor in assignment.submissions:
            raise ValueError("This work has already been submitted.")
        if action == "extension" and actor in assignment.requests:
            raise ValueError("This request has already been sent.")
        if action in ("grade","decide"):
            student = extra["student"] = text(data, "student", 128)
            if student == actor:
                raise PermissionError()
            if action == "grade":
                if student not in assignment.submissions:
                    raise ValueError("Submission unavailable.")
                extra["version"] = str(assignment.submissions[student].version)
                if data.get("version") != extra["version"]:
                    raise ValueError("This grade changed. Refresh to review it.")
            elif student not in assignment.requests or assignment.requests[student].decision or "state" in assignment.requests[student]:
                raise ValueError("No pending request.")
    return json.dumps([action,extra],separators=(",",":"))


def private_drafts(course, actor):
    result = {}
    for key, draft in course.users[actor].get("drafts", {}).items():
        action, extra = json.loads(key)
        try:
            draft_key(course,actor,action,extra)
        except (PermissionError, ValueError):
            continue  # A role, decision or grade version has changed.
        result[key] = dict(fields=json.loads(draft.content), revision=draft.revision, saved=draft.saved)
    return result


def edit_draft(db, course, actor, data):
    """Version-check all edits, including discard and the final publish transaction."""
    editing = data["action"] == "draft"
    action = data.get("kind") if editing else data["action"]
    key = draft_key(course,actor,action,data)
    user = course.users[actor]
    existing = user.get("drafts", {}).get(key)
    if data.get("revision") != (existing.revision if existing else None):
        raise ValueError("This draft changed elsewhere. Copy your text before refreshing.")
    if not editing or data.get("discard") is True:
        if existing:
            del user.drafts[key]
        return dict(revision=None)
    fields = data.get("fields")
    limits = DRAFT_FIELDS[action]
    if action in consideration.DRAFTS and isinstance(fields,dict):
        fields.setdefault("proposed" if action=="requestSupport" else "deadline","")
    if not isinstance(fields,dict) or fields.keys()!=limits.keys():
        raise ValueError("Unexpected draft fields.")
    for field, limit in limits.items():
        if not isinstance(fields[field],str) or len(fields[field])>limit:
            raise ValueError(f"Use up to {limit} characters for {field}.")
    if "drafts" not in user:
        user.drafts = db.Dict()
    if existing is None:
        existing = user.drafts[key] = db.Object()
    existing.content = json.dumps(fields,ensure_ascii=False)
    existing.saved = now()
    existing.revision = secrets.token_hex(16)
    return dict(revision=existing.revision,saved=existing.saved)


def operate(db, course, actor, data):
    """Resolve permissions and targets from current stored state on every action."""
    user = course.users[actor]
    action = data.get("action")
    if action == "read":
        return
    if not any(action in PERMISSIONS[r] for r in roles(user)):
        raise PermissionError()
    if action == "enroll":
        if course.mode=="demo" and data.get("username") not in db.course.users:
            raise ValueError("Choose a fictional account from the original test roster.")
        data["username"] = account(db, course, text(data,"username",128), data.get("roles",data.get("role")))
        return
    if action == "roles":
        name = data["username"] = text(data,"username",128)
        if name == actor or name == course.get("founder") or name not in course.users:
            raise PermissionError()
        set_roles(db,course.users[name],data.get("roles"))
        return
    if action == "access":
        name = data["username"] = text(data, "username", 128)
        if name == actor or name == course.get("founder") or name not in course.users or type(data.get("enabled")) is not bool:
            raise ValueError("Choose another enrolled account.")
        course.users[name].enabled = data["enabled"]
        return
    if action == "post":
        a = course.assignments[secrets.token_hex(12)] = db.Object()
        a.title = text(data, "title", 120)
        a.instructions = text(data, "instructions")
        a.due = text(data, "due", 120)
        a.submissions = db.Dict()
        a.requests = db.Dict()
        a.discussion = db.List()
        return
    key = text(data, "id", 24)
    if key not in course.assignments:
        raise ValueError("Assignment unavailable.")
    a = course.assignments[key]
    if action == "submit":
        if actor in a.submissions:
            raise ValueError("Already submitted. Your original work is preserved.")
        s = a.submissions[actor] = db.Object()
        s.work = text(data, "work", 50000)
        s.submitted = now()
        s.version = 1
        s.grade = ""
        s.feedback = ""
    elif action == "grade":
        student = data["student"] = text(data, "student", 128)
        if student == actor:
            raise PermissionError()
        if student not in a.submissions:
            raise ValueError("Submission unavailable.")
        s = a.submissions[student]
        if str(s.version) != data.get("version"):
            raise ValueError("This grade changed. Refresh to review it.")
        if "history" not in s:
            s.history = db.List()
        if s.grade:
            old = db.Object()
            for field in ("grade","feedback","graded_by","graded_at","version"):
                old[field] = s[field]
            s.history.append(old)
        s.grade = text(data, "grade", 50)
        s.feedback = text(data, "feedback")
        s.graded_by = actor
        s.graded_at = now()
        s.version += 1
    elif action == "extension":
        if actor in a.requests:
            raise ValueError("An extension request already exists.")
        r = a.requests[actor] = db.Object()
        r.request = text(data, "request", 1000)
        r.decision = ""
    elif action == "decide":
        student = data["student"] = text(data, "student", 128)
        if student == actor:
            raise PermissionError()
        if student not in a.requests or a.requests[student].decision:
            raise ValueError("No pending request.")
        a.requests[student].decision = text(data, "decision", 1000)


class Course:
    """Authenticate in the configured mode and authorize each operation against the roster."""

    def __init__(self, path, origin, *, demo=False, directory=None, budget=360, workspaces=None):
        self.path = path
        self.origin = origin
        if demo and directory is not None:
            raise ValueError("The simulation cannot use university credentials.")
        self.lock = RLock()
        self.workspaces = workspaces
        self.binds = BoundedSemaphore(4)
        self.sessions = None
        mode = "demo" if demo else "university-ldap" if directory is not None else "university-sso"
        with Storage(path, readonly=True) as db:
            if "course" not in db or db.course.mode != mode:
                raise ValueError("Choose a course database for this authentication mode.")

        if directory is not None:
            with Storage(path) as db, db.transaction():
                welcome.initialize(db)
                if "installation" not in db.course:
                    db.course.installation = secrets.token_hex(16)
                scope = db.course.installation + "|" + (origin or "")
            self.sessions = CourseSessions(directory, path, budget, scope)

    def enrolled(self, name):
        with self.lock, Storage(self.path, readonly=True) as db:
            return self.is_developer(db,name) or any(active(c,name) for c in offerings(db).values())

    def is_developer(self,db,name):
        return bool(self.sessions and self.workspaces and developer.member(db,name))

    def development(self,env,data,headers):
        if not self.sessions or not self.workspaces:
            raise PermissionError()
        action = data["action"]
        if action=="serverAdmin":
            from .administration import request
            def check_admin():
                with self.lock, Storage(self.path,readonly=True) as db:
                    identity,clock = self.sessions.authenticate(env,headers,touch=False)
                    if (not identity or data.get("actor")!=identity or self.sessions.preview(env)
                            or not self.is_developer(db,identity) or not developer.administrator(db,identity)):
                        raise PermissionError()
                    return identity,clock
            actor,_ = check_admin()
            panel = request(self.workspaces,actor,data.get("operation"))
            return dict(panel=panel,clock=check_admin()[1])
        with self.lock:
            name,clock = self.sessions.authenticate(env,headers,touch=action!="developerStatus")
            if not name:
                return None
            if self.sessions.preview(env) or data.get("actor",name)!=name:
                raise PermissionError()
            if action in ("welcomeReview","welcomePublish","contentReview","contentPublish"):
                with Storage(self.path) as db, db.transaction():
                    if not self.is_developer(db,name) or data.get("actor") != name:
                        raise PermissionError()
                    component = data.get("component") if action.startswith("content") else "welcomePage"
                    result = (welcome.review(db,name,component) if action.endswith("Review")
                              else welcome.publish(db,name,data,component))
                    return dict(**result,clock=clock)
            with Storage(self.path,readonly=True) as db:
                if not self.is_developer(db,name):
                    raise PermissionError()
                if action=="developerStatus":
                    return dict(actor=name,clock=clock,administrator=developer.administrator(db,name))
                if action=="live":
                    return dict(view=developer.inspect_live(db,data.get("path")),clock=clock)
            if action!="develop":
                raise PermissionError()
            message = data.get("message")
            if message is not None and type(message) is not dict:
                raise PermissionError()
            if message and any(k in message for k in ("sender","edit","operation")):
                with self.sessions.store() as log:
                    self.sessions.record(log,name,"workspace execution" if "sender" in message else "inspector edit")
        # A slow Workspace command must not hold the course transaction lock.
        try:
            result = developer.interact(self.workspaces,name,message)
        except (OSError,ValueError):
            return dict(error="Your development workspace is unavailable. Try again shortly.",clock=clock)
        with self.lock, Storage(self.path,readonly=True) as db:
            current,clock = self.sessions.authenticate(env,headers,touch=False)
            if current!=name or not self.is_developer(db,name) or self.sessions.preview(env):
                raise PermissionError()
        return dict(result,clock=clock)

    def request(self, data, name):
        with self.lock, Storage(self.path) as db, db.transaction():
            courses = offerings(db)
            choices = {k:c for k,c in courses.items() if active(c,name)}
            allowed = self.is_developer(db,name)
            if allowed and not choices and data["action"]=="read" and data.get("actor",name)==name and "offering" not in data:
                return dict(view=dict(actor=name,name=name,developer=True,ldap=True,offerings=[],preview=False))
            if not choices or data.get("actor",name) != name:
                raise PermissionError()
            action = data["action"]
            if "preview" in data and action != "preview":
                raise PermissionError()
            key = data.get("offering", next(iter(choices)) if action=="read" else "main")
            if key not in choices:
                raise PermissionError()
            course = choices[key]
            manager = active(db.course,name) and db.course.get("founder") == name
            target = name
            if action == "draft":
                return edit_draft(db,course,name,data)
            if action=="reply":  # Retired public endpoint. Preserve old drafts for recovery.
                raise PermissionError()
            if action in DRAFT_FIELDS:
                edit_draft(db,course,name,data)
            administrative = {"create","identify","settings","roles","access","enroll","reviewRoster","importRoster"}
            if action in administrative:
                if "instructor" not in roles(course.users[name]):
                    raise PermissionError()
                if data.get("adminVersion",course.get("adminVersion",0))!=course.get("adminVersion",0):
                    raise ValueError("The course changed. Refresh before making changes.")
            focus = None
            if action in consideration.ACTIONS:
                consideration.apply(db,course,name,roles(course.users[name]),data,text,now)
            elif action in discussions.ACTIONS:
                focus = discussions.operate(db,course,name,roles(course.users[name]),data,text,lambda: now("microseconds"))
            elif action in ("reviewRoster","importRoster"):
                if not manager or course.mode!="university-ldap":
                    raise PermissionError()
                if action=="reviewRoster":
                    return dict(plan=classlist.plan(course,data.get("csv"),roles))
                data["summary"] = classlist.apply(db,course,data,roles,account)
            elif action=="settings":
                course.title = text(data,"title",100)
                contact, email = data.get("contact",""), data.get("contactEmail","")
                if not isinstance(contact,str) or not isinstance(email,str):
                    raise ValueError("Use a name and email address.")
                contact,email = contact.strip(),email.strip()
                if len(contact)>120 or len(email)>254 or (email and not re.fullmatch(r"[^@\s]+@[^@\s]+",email)):
                    raise ValueError("Check the instructor contact name and email address.")
                course.contact, course.contactEmail = contact,email
            elif action in ("create","identify"):
                if "instructor" not in roles(course.users[name]) or (action=="create" and not manager):
                    raise PermissionError()
                code, term = text(data,"code",32).upper(), text(data,"term",3).upper()
                if not re.fullmatch(r"[WFS][0-9]{2}",term) or not re.fullmatch(r"[A-Z0-9*_.-]+",code):
                    raise ValueError("Use a course code and a term such as F26.")
                if any(c.get("code")==code and c.get("term")==term for c in courses.values()):
                    raise ValueError("That offering already exists.")
                if action=="create":
                    if "offerings" not in db:
                        db.offerings = db.Dict()
                    key = secrets.token_hex(12)
                    course = choices[key] = db.offerings[key] = db.Object()
                    course.title = text(data,"title",100)
                    course.mode = db.course.mode
                    course.users, course.assignments = db.Dict(), db.Dict()
                    course.founder = account(db,course,name,"instructor")
                    if data.get("instructor"):
                        if course.mode=="demo":
                            raise ValueError("Use the test roster to add fictional staff.")
                        data["instructor"] = account(db,course,text(data,"instructor",128),"instructor")
                elif "term" in course:
                    raise ValueError("Create a new offering for a different term.")
                course.code, course.term = code,term
            elif action == "preview":
                target = data["username"] = text(data,"username",128)
                if ("instructor" not in roles(course.users[name]) or not active(course,target)
                    or "instructor" in roles(course.users[target])):
                    raise PermissionError()
            else:
                operate(db,course,name,data)
            if action in administrative:
                course.adminVersion = course.get("adminVersion",0)+1
            if action in administrative or action in {"preview","grade","decide","reviewSupport"}:
                audit(db,course,name,data)
            view = visible(course,target)
            if target == name:
                if allowed:
                    view["developer"] = True
                view["drafts"] = private_drafts(course,name)
            view.update(founder=course.get("founder") if "roster" in view else None, actor=name, preview=target!=name, manager=manager and name==target,
                        offering=key, offerings=[describe(c,k) for k,c in choices.items()])
            if action in consideration.ACTIONS:
                view["focusRequest"] = {k:data[k] for k in ("id","student","kindOfRequest")}
            if focus:
                view["focusThread"] = focus
            if "application" in db and "requestGuide" in db.application:
                view["requestGuide"] = welcome.values(db.application.requestGuide,"requestGuide")
            if "application" in db and "discussionGuide" in db.application:
                view["discussionGuide"] = welcome.values(db.application.discussionGuide,"discussionGuide")
            if action=="importRoster":
                view["importSummary"] = data["summary"]
            return dict(view=view)

    def dispatch(self, env, data, headers):
        name = env.get("webjects.subject")
        sessions = self.sessions
        action = data["action"]
        if action in ("develop","developerStatus","serverAdmin","live","welcomeReview","welcomePublish","contentReview","contentPublish"):
            return self.development(env,data,headers)
        login = None
        if sessions and action=="login":
            if not self.binds.acquire(blocking=False):
                headers.append(("Retry-After","3"))
                return {"busy": True}
            try:
                login = sessions.verify(data,self.enrolled)
            finally:
                self.binds.release()
            if not login:
                return None
        with self.lock:
            if sessions:
                if action=="logout":
                    sessions.forget(sessions.token(env),headers)
                    return dict(signedOut=True)
                if login and not self.enrolled(login):
                    return None
                name, clock = sessions.authenticate(env,headers,login,touch=action not in ("status","draft"))
                if not name:
                    return None
                if login:
                    data = {"action":"read"}
                protected = discussions.ACTIONS | consideration.ACTIONS | {"extension","decide"}
                if (action in protected or (action=="draft" and data.get("kind") in protected)) and sessions.preview(env):
                    raise PermissionError()
                if action in ("continue","status"):
                    if data.get("actor")!=name or not self.enrolled(name):
                        raise PermissionError()
                    return dict(clock=clock)
            result = self.request(data,name)
            if sessions:
                if action in ("preview","read","login"):
                    sessions.preview(env,action=="preview")
                if action=="access" and not data["enabled"]:
                    sessions.revoke(data["username"])
                result["clock"] = clock
            return result

    def __call__(self, env, start_response):
        headers = []
        def send(code, content, mime="application/json"):
            start_response(code, headers + [("Content-Type", mime+"; charset=utf-8"), ("Cache-Control","no-store"),
                                  ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                                  ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")])
            return [content]
        if env.get("HTTP_HOST") != self.origin[8:]:
            return send("403 Forbidden", b"{}")
        path = env["PATH_INFO"]
        assets = {"/": ("course.html","text/html"), "/course.js": ("course.js","text/javascript"),
                  "/course.css": ("course.css","text/css")}
        if env["REQUEST_METHOD"] == "GET" and path in assets:
            file, mime = assets[path]
            content = Path(__file__).with_name(file).read_bytes()
            if path=="/" and self.sessions:
                with self.lock, Storage(self.path,readonly=True) as db:
                    page = db.application.welcomePage
                    banner = (f'<template id="welcome"><section class="welcome-card"><h2>{escape(page.heading)}</h2>'
                              f'<p>{escape(page.message)}</p></section></template>')
                    notice = db.application.cookieDisclosure
                    disclosure = (f'<template id="cookie-disclosure"><small>{escape(notice.summary)}</small>'
                                  f'<details class="cookie-notice"><summary>{escape(notice.heading)}</summary>'
                                  f'<p>{escape(notice.message)}</p></details></template>')
                    fragments = (banner if self.workspaces else "") + disclosure
                    content = content.replace(b"<main>",fragments.encode()+b"<main>")
            return send("200 OK", content, mime)
        protected = {"/developer": ("index.html","text/html"),
                     "/developer/desktop.js": ("desktop.js","text/javascript"),
                     "/developer/style.css": ("style.css","text/css"),
                     "/developer/session.js": ("session.js","text/javascript")}
        if path in protected and env["REQUEST_METHOD"]=="GET":
            try:
                status = self.development(env,dict(action="developerStatus"),headers)
            except PermissionError:
                return send("403 Forbidden",b"{}")
            if not status:
                if path == "/developer":
                    headers.append(("Location", "/"))
                    return send("303 See Other", b"", "text/html")
                return send("401 Unauthorized",b"{}")
            file,mime = protected[path]
            if file=="session.js":
                content=Path(__file__).with_name("developer.js").read_bytes()
            else:
                content=(developer.STARTER/file).read_bytes()
            if file=="index.html":
                content=content.replace(b'Local desktop',b'Developer Mode').replace(b'"/style.css"',b'"/developer/style.css"')
                content=content.replace(b'<script defer src="/desktop.js">',b'<script defer src="/developer/session.js"></script><script defer src="/developer/desktop.js">')
            return send("200 OK",content,mime)
        if path != "/course" or env["REQUEST_METHOD"] != "POST":
            return send("404 Not Found", b"{}")
        if env.get("HTTP_ORIGIN") != self.origin or env.get("CONTENT_TYPE") != "application/json":
            return send("403 Forbidden", b"{}")
        try:
            size = int(env.get("CONTENT_LENGTH") or "0")
            if not 0 < size <= 262144:
                return send("413 Content Too Large", b"{}")
            data = json.loads(env["wsgi.input"].read(size))
            if not isinstance(data, dict) or not isinstance(data.get("action"), str):
                raise ValueError("Invalid request.")
            result = self.dispatch(env,data,headers)
            if result and result.get("busy"):
                return send("429 Too Many Requests", b'{"error":"Sign-in is busy. Try again in a few seconds."}')
            if result is None:
                return send("401 Unauthorized", b'{"login":"ldap"}')
            return send("200 OK", json.dumps(result).encode())
        except TryLater:
            headers.append(("Retry-After", "60"))
            return send("429 Too Many Requests", b'{"error":"Please wait a minute before trying again."}')
        except DirectoryUnavailable:
            return send("503 Service Unavailable", b'{"error":"University sign-in is unavailable. Please try again later."}')
        except PermissionError:
            return send("403 Forbidden", b'{"error":"University sign-in and an active course enrollment are required for this action."}')
        except (ValueError, TypeError, RecursionError) as error:
            message = str(error) if type(error) is ValueError else "Check your entry."
            return send("400 Bad Request", json.dumps(dict(error=message)).encode())


def gateway(course):
    # Mounted only on the dedicated mutually authenticated proxy listener.
    def app(env, respond):
        subject = env.get("HTTP_X_WEBJECTS_SUBJECT", "")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,127}", subject):
            respond("403 Forbidden", [("Cache-Control", "no-store")])
            return [b"University sign-in required."]
        env["webjects.subject"] = subject
        return course(env, respond)
    return app


def main():
    import argparse
    import ssl
    from urllib.parse import urlsplit
    from .transport import HTTPS

    parser = argparse.ArgumentParser(description="Course backend for university LDAP or an SSO gateway.")
    parser.add_argument("store", type=Path)
    parser.add_argument("--init", action="store_true", help="enroll the first instructor offline and exit")
    parser.add_argument("--assign-manager", metavar="USERNAME", help="offline upgrade for an existing store without a founding instructor")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--auth", choices=("gateway", "ldap"), default="gateway")
    parser.add_argument("--ldap-budget", type=int, default=360, help="maximum binds per rolling minute")
    parser.add_argument("--workspaces",type=Path,help="Directory of private developer worker sockets")
    parser.add_argument("--ldap-ca", type=Path, default=SYSTEM_CA, help="CA bundle for verified university LDAPS")
    parser.add_argument("--gateway-ca", type=Path, help="dedicated client CA for the SSO gateway only")
    parser.add_argument("--origin", help="Browser HTTPS origin, including a nonstandard port")
    args = parser.parse_args()
    if args.assign_manager:
        if args.init or not args.store.is_file():
            parser.error("Choose an existing course store.")
        with Storage(args.store) as db, db.transaction():
            c = db.course
            name = args.assign_manager
            if "founder" in c or not active(c,name) or "instructor" not in roles(c.users[name]):
                parser.error("Select an active instructor on a legacy store without a manager.")
            c.founder = name
        return
    if args.init:
        if args.store.exists():
            parser.error("Choose a new course database.")
        title = input("Course name: ")
        user = input("First instructor Central Login username: " if args.auth == "ldap" else "First instructor SSO identifier: ")
        initialize(args.store, title, user, ldap=args.auth == "ldap")
        return
    if not all((args.cert, args.key, args.origin)):
        parser.error("Provide --origin, --cert and --key.")
    if args.auth == "gateway" and not args.gateway_ca:
        parser.error("The SSO gateway requires --gateway-ca.")
    if args.auth == "ldap" and args.gateway_ca:
        parser.error("Choose one authentication mode.")
    parsed = urlsplit(args.origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or args.origin != "https://" + parsed.netloc:
        parser.error("Use an HTTPS origin without a path or trailing slash.")
    if args.auth == "ldap":
        try:
            directory = UniversityDirectory(args.ldap_ca)
        except (ImportError, OSError) as exc:
            parser.error(f"Check python-ldap and the LDAP CA file: {exc}")
        app = Course(args.store, args.origin, directory=directory, budget=args.ldap_budget, workspaces=args.workspaces)
        server = HTTPS(app, args.port, args.cert, args.key, threads=8)
    else:
        app = Course(args.store, args.origin)
        server = HTTPS(gateway(app), args.port, args.cert, args.key)
        server.context.load_verify_locations(cafile=str(args.gateway_ca))
        server.context.verify_mode = ssl.CERT_REQUIRED
    print(args.auth, "course backend", server.origin, flush=True)
    try:
        server.serve_forever()
    finally:
        server.listener.close()


if __name__ == "__main__":
    main()
