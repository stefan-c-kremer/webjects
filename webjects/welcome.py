"""Shared publication of explicitly registered classless content objects."""
import json
import time
from pathlib import Path

STARTER = Path(__file__).resolve().parent.parent / "images" / "academic-006"
FIELDS = {"requestGuide": ("heading", "message"),
          "discussionGuide": ("heading", "message"),
          "welcomePage": ("heading", "message"),
          "cookieDisclosure": ("summary", "heading", "message")}
LIMITS = {"heading":120, "summary":240, "message":3000}


def fields(component):
    if type(component) is not str or component not in FIELDS:
        raise ValueError("Unknown content object.")
    return FIELDS[component]


def values(page, component):
    return {key:page[key] for key in fields(component)}


def validate(draft, component):
    if type(draft) is not dict or set(draft) != set(fields(component)):
        raise ValueError("Check the content fields.")
    for name, text in draft.items():
        limit = LIMITS[name]
        if (type(text) is not str or len(text)>limit or
                any((ord(c)<32 and (c!="\n" or name!="message")) or 0xd800<=ord(c)<=0xdfff for c in text)):
            raise ValueError(f"Use plain text for {name} (up to {limit} characters).")
        if not text.strip() and (component,name)!=("welcomePage","message"):
            raise ValueError(f"Enter a {name} before publishing.")
    return draft


def ensure_component(db, component, starter=STARTER):
    keys = fields(component)
    if component not in db.application:
        nodes = json.loads((starter/"image.json").read_bytes())["nodes"]
        app, = (k for k,v in nodes.items() if v.get("owner")==["root","application"])
        obj, = (v for v in nodes.values() if v.get("owner")==[app,component])
        initial = validate({f["key"]:f["value"] for f in obj["fields"]},component)
        page = db.application[component] = db.Object()
        for key in keys:
            page[key] = initial[key]
    return db.application[component]


def ensure(db, heading="Welcome"):
    """Preserve the boot-004 migration."""
    if "welcomePage" not in db.application:
        page = db.application.welcomePage = db.Object()
        page.heading = heading
        page.message = ""
    return db.application.welcomePage


def initialize(db):
    if "application" not in db:
        db.application = db.Object()
    for component in FIELDS:
        page = ensure_component(db,component)
        if "history" not in page:
            validate(values(page,component),component)
            page.history = db.List()
            record(db,page,"system",component)
    return db.application.welcomePage


def record(db,page,actor,component):
    entry = db.Object()
    for key in fields(component):
        entry[key] = page[key]
    entry.actor, entry.stamp = actor, int(time.time())
    page.history.append(entry)


def publisher(db,name):
    return ("security" in db and "groups" in db.security and "publishers" in db.security.groups
            and db.security.groups.publishers.members.get(name) is True)


def review(db,name,component="welcomePage"):
    fields(component)
    page = db.application[component]
    count = len(page.history)
    history = []
    for i in range(count-1,max(-1,count-21),-1):
        item = page.history[i]
        history.append(dict(**values(item,component),actor=item.actor,stamp=item.stamp,revision=i+1))
    return dict(history=history,canPublish=publisher(db,name))


def publish(db,name,data,component="welcomePage"):
    fields(component)
    if not publisher(db,name):
        raise PermissionError()
    page = db.application[component]
    count = len(page.history)
    if type(data.get("revision")) is not int or data["revision"] != count:
        raise ValueError("The live page changed. Preview again before publishing.")
    if "restore" in data:
        index = data["restore"]
        if type(index) is not int or not 1<=index<count:
            raise ValueError("Choose an earlier revision.")
        draft = values(page.history[index-1],component)
    else:
        draft = data.get("draft")
    validate(draft,component)
    if draft != values(page,component):
        for key in fields(component):
            page[key] = draft[key]
        record(db,page,name,component)
    return review(db,name,component)


def grant(db,name):
    from .developer import member
    if not member(db,name):
        raise ValueError("Grant developer access first.")
    groups = db.security.groups
    if "publishers" not in groups:
        group = groups.publishers = db.Object()
        group.members = db.Dict()
    groups.publishers.members[name] = True
