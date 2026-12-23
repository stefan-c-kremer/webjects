"""Course-local, classless conversations. Author and privileges come from the session."""
import secrets
import time

STAFF = {"uta","gta","ta","instructor"}
CATEGORIES = ("requirements","howTo","debugging","grading","other")
AUDIENCES = ("staff","instructors")
ACTIONS = {"ask","revise","respond","claim","release","skip","closeThread","reopenThread"}
DRAFTS = {"ask":{"subject":120,"message":4000,"category":20,"audience":20,"assignment":24},
          "revise":{"subject":120,"message":4000},
          "respond":{"message":4000,"parent":24}}


def authorized_staff(roles, audience):
    return "instructor" in roles if audience=="instructors" else bool(STAFF.intersection(roles))


def can_read(thread, name, roles):
    return thread.audience in AUDIENCES and (name==thread.author or authorized_staff(roles,thread.audience))


def lookup(course, name, roles, key):
    if type(key)!=str or key not in course.get("threads",{}):
        raise PermissionError()
    thread = course.threads[key]
    if not can_read(thread,name,roles):
        raise PermissionError()
    return thread


def holder(course, thread):
    name = thread.claimed
    if not name or thread.until <= time.time() or name not in course.users:
        return ""
    u = course.users[name]
    if u.enabled and authorized_staff(u.get("roles",[u.role]),thread.audience):
        return name
    return ""


def view(course,name,roles):
    result = []
    for key,t in course.get("threads",{}).items():
        if not can_read(t,name,roles):
            continue
        staff = authorized_staff(roles,t.audience) and name!=t.author
        claimed = holder(course,t)
        result.append(dict(key=key,subject=t.subject,author=t.author,category=t.category,
                           audience=t.audience,assignment=t.assignment,state=t.state,version=t.version,
                           staff=staff,manage=name==t.author or "instructor" in roles,
                           claimed=claimed if staff else "",skipped=staff and name in t.skipped,
                           updated=t.updated, messages=[dict(m) for m in t.messages]))
    return sorted(result,key=lambda t:t["updated"],reverse=True)


def check_topic(course, author, assignment, category, *, audience=None, exclude=None):
    """One pending question per topic, even across different private audiences."""
    for key, other in course.get("threads", {}).items():
        if key == exclude or (other.author, other.assignment, other.category) != (author, assignment, category):
            continue
        if other.state == "open":
            raise ValueError("This topic has a pending question. Refresh and update or close it first.")
        if audience == other.audience:
            raise ValueError("This topic already has a conversation. Open it to continue or reopen it.")


def operate(db,course,name,roles,data,text,now):
    action = data["action"]
    if action=="ask":
        category, audience, assignment = (data.get(k) for k in ("category","audience","assignment"))
        if category not in CATEGORIES or audience not in AUDIENCES:
            raise ValueError("Choose a question type and audience.")
        if category=="grading" and audience!="instructors":
            raise ValueError("Send grading questions to instructors only.")
        if type(assignment)!=str or (assignment and assignment not in course.assignments):
            raise ValueError("Choose an assignment in this offering or the whole course.")
        check_topic(course, name, assignment, category, audience=audience)
        if "threads" not in course:
            course.threads = db.Dict()
        key = secrets.token_hex(12)
        t = course.threads[key] = db.Object()
        t.author, t.subject = name, text(data,"subject",120)
        t.assignment, t.audience, t.category = assignment,audience,category
        t.messages, t.skipped = db.List(),db.Dict()
        t.state, t.version, t.claimed, t.until = "open",0,"",0
        parent, kind = "", "question"
    else:
        key = data.get("thread")
        t = lookup(course,name,roles,key)
        if type(data.get("version"))!=int or data["version"]!=t.version:
            raise ValueError("This thread changed. Refresh and review it before continuing.")
        staff = authorized_staff(roles,t.audience) and name!=t.author
        owner = holder(course,t)
        if action in ("closeThread","reopenThread"):
            if name!=t.author and "instructor" not in roles:
                raise PermissionError()
            if (t.state=="closed") != (action=="reopenThread"):
                raise ValueError("The thread status changed.")
            if action=="reopenThread":
                check_topic(course,t.author,t.assignment,t.category,exclude=key)
            t.state = "closed" if action=="closeThread" else "open"
            t.claimed, t.skipped = "",db.Dict()
            t.updated = now()
        elif action in ("claim","release","skip"):
            if not staff or t.state!="open":
                raise PermissionError()
            if action=="release":
                if owner!=name and "instructor" not in roles:
                    raise PermissionError()
                t.claimed = ""
            elif action=="claim":
                if owner:
                    raise ValueError("A staff member has already claimed this question.")
                t.claimed,t.until = name,int(time.time())+900
                if name in t.skipped:
                    del t.skipped[name]
            else:
                t.skipped[name] = True
                if owner==name:
                    t.claimed = ""
        elif action=="revise":
            if name!=t.author:
                raise PermissionError()
            last = t.messages[len(t.messages)-1]
            if t.state!="open" or last.author!=name:
                raise ValueError("Only a pending question can be updated.")
            subject, message = text(data,"subject",120), text(data,"message",4000)
            if (subject,message)==(t.subject,last.message):
                raise ValueError("Change the subject or question before updating.")
            t.subject = subject
            last.message, last.date, last.revised = message, now(), True
            t.updated, t.skipped = last.date, db.Dict()
        elif action=="respond":
            if t.state=="closed":
                raise ValueError("Reopen the thread before replying.")
            if not staff:
                if t.state=="open" and t.messages[len(t.messages)-1].author==name:
                    raise ValueError("Update your pending question instead of posting a follow-up.")
                check_topic(course,t.author,t.assignment,t.category,exclude=key)
            if staff and owner and owner!=name:
                raise ValueError("Another staff member is working on this question.")
            parent = data.get("parent")
            if not any(m.key==parent for m in t.messages):
                raise ValueError("Select a message in this thread.")
            kind = "answer" if staff else "follow-up"
        else:
            raise PermissionError()
    if action in ("ask","respond"):
        m = db.Object()
        m.key, m.parent, m.author, m.kind = secrets.token_hex(12),parent,name,kind
        m.message, m.date = text(data,"message",4000),now()
        t.messages.append(m)
        if kind=="answer":
            t.state,t.claimed = "answered",""
        elif kind=="follow-up":
            t.state,t.skipped = "open",db.Dict()
        t.updated = m.date
    t.version += 1
    return key
