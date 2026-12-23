"""Private request timelines within one offering. Old extension objects stay in place."""
from datetime import datetime

ACTIONS = {"requestSupport", "reviewSupport", "withdrawSupport"}
DRAFTS = {
    "requestSupport": {"request": 2000, "proposed": 16},
    "reviewSupport": {"decision": 2000, "outcome": 16, "deadline": 16},
}
PENDING = ("pending", "clarify")


def state(record):
    if record is None:
        return "new"
    return record.get("state", "recorded" if record.decision else "pending")


def legacy_events(record, student):
    yield dict(actor=student, status="pending", message=record.request, date="", deadline="")
    if record.decision:
        yield dict(actor="", status="recorded", message=record.decision, date="", deadline="")


def visible(scope, name, instructor, assignment):
    result = []
    for kind, field in (("extension","requests"), ("consideration","considerations")):
        if not assignment and kind=="extension":
            continue
        records = scope.get(field,{})
        for student in records if instructor else [name]:
            if student not in records:
                continue
            r = records[student]
            events = [dict(item) for item in r.history] if "history" in r else list(legacy_events(r,student))
            result.append(dict(student=student, kind=kind, id=assignment, status=state(r),
                               version=r.get("version",0), proposed=r.get("proposed",""),
                               approved=r.get("approved",""), request=r.request,
                               updated=events[-1]["date"], events=events))
    return result


def target(course, actor, roles, action, data):
    key, kind = data.get("id"), data.get("kindOfRequest")
    if type(key)!=str or (key and key not in course.assignments):
        raise ValueError("Choose an assignment in this offering.")
    if kind not in ("extension","consideration") or (kind=="extension" and not key):
        raise ValueError("An extension needs an assignment.")
    scope = course.assignments[key] if key else course
    field = "requests" if kind=="extension" else "considerations"
    student = data.get("student")
    if type(student)!=str or student not in course.users:
        raise PermissionError()
    if action=="reviewSupport":
        if "instructor" not in roles or actor==student:
            raise PermissionError()
    elif "student" not in roles or actor!=student:
        raise PermissionError()
    record = scope.get(field,{}).get(student)
    version = record.get("version",0) if record is not None else 0
    if type(data.get("version"))!=int or data["version"]!=version:
        raise ValueError("This request changed. Refresh and review it before continuing.")
    if action!="requestSupport" and state(record) not in PENDING:
        raise ValueError("There is no outstanding request.")
    if action=="reviewSupport" and state(record)=="clarify":
        raise ValueError("Waiting for the student to reply.")
    return scope,field,record,dict(id=key,kindOfRequest=kind,student=student,version=version)


def deadline(value, original):
    try:
        instant = datetime.fromisoformat(value)
        if instant.isoformat(timespec="minutes")!=value or len(value)!=16:
            raise ValueError()
    except (TypeError, ValueError):
        raise ValueError("Choose a date and time for the extension.") from None
    try:
        due = datetime.fromisoformat(original)
    except ValueError:
        return value  # Older assignments accept free-text deadlines.
    if due.tzinfo is None and instant<=due:
        raise ValueError("Choose a deadline later than the current deadline.")
    return value


def apply(db, course, actor, roles, data, text, now):
    action = data["action"]
    scope,field,r,identity = target(course,actor,roles,action,data)
    student = identity["student"]
    extension = field=="requests"
    if field not in scope:
        scope[field] = db.Dict()
    if r is None:
        r = scope[field][student] = db.Object()
        r.history = db.List()
    elif "history" not in r:
        r.history = db.List()
        for item in legacy_events(r,student):
            event = db.Object()
            for k,v in item.items():
                event[k] = v
            r.history.append(event)
    date = ""
    if action=="requestSupport":
        if extension:
            date = deadline(data.get("proposed"), r.get("approved","") or scope.due)
        elif data.get("proposed"):
            raise ValueError("Use an extension to request a deadline.")
        message = text(data,"request",2000)
        if r.get("state")=="pending" and (message,date)==(r.request,r.proposed):
            raise ValueError("Change the request before updating.")
        r.request, r.proposed, r.decision = message, date, ""
        status = "pending"
    elif action=="withdrawSupport":
        status, message = "withdrawn", ""
    else:
        status = data.get("outcome")
        if status not in ("approved","declined","clarify"):
            raise ValueError("Choose an outcome.")
        if extension and status=="approved":
            date = deadline(data.get("deadline"), r.get("approved","") or scope.due)
            r.approved = date
        elif data.get("deadline"):
            raise ValueError("Only an approved extension can set a deadline.")
        message = r.decision = text(data,"decision",2000)
    r.state, r.version = status, identity["version"]+1
    event = db.Object()
    event.actor, event.status, event.date = actor, status, now("microseconds")
    event.message, event.deadline = message, date
    r.history.append(event)
