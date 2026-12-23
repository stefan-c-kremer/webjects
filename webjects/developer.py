"""Site-level membership and the narrow boundary to private Desktop workers."""
import json
from pathlib import Path
import socket
import time

from . import Storage
from .directory import UID

from .welcome import FIELDS, STARTER
LIMIT = 2 * 1024 * 1024


def member(db, name):
    if not isinstance(name, str) or not UID.fullmatch(name) or "security" not in db:
        return False
    users = db.security.groups.developers.members
    return name in users and users[name] is True


def administrator(db, name):
    return (member(db,name) and "serverAdministrators" in db.security.groups
            and db.security.groups.serverAdministrators.members.get(name) is True)


def set_administrator(db, name, enabled):
    if not member(db,name):
        raise ValueError("A server administrator must already be a developer.")
    groups = db.security.groups
    if "serverAdministrators" not in groups:
        group = groups.serverAdministrators = db.Object()
        group.members, group.changes = db.Dict(), db.List()
    group = groups.serverAdministrators
    if administrator(db,name) != enabled:
        if enabled:
            group.members[name] = True
        else:
            del group.members[name]
        change = db.Object()
        change.name, change.enabled, change.stamp = name, enabled, int(time.time())
        group.changes.append(change)


def membership(path, name, enabled):
    """Operator-only operation. Never derive membership from a roster or starter."""
    if not UID.fullmatch(name) or not Path(path).is_file():
        raise ValueError("Choose an existing LDAP image and an exact Central Login username.")
    with Storage(path) as db, db.transaction():
        if db.course.mode != "university-ldap":
            raise ValueError("Only a university LDAP course image supports this group.")
        if "security" not in db:
            db.security = db.Object()
            db.security.groups = db.Object()
            group = db.security.groups.developers = db.Object()
            group.members = db.Dict()
            group.changes = db.List()
        group = db.security.groups.developers
        if not enabled and administrator(db,name):
            set_administrator(db,name,False)
        if not enabled and "publishers" in db.security.groups:
            members = db.security.groups.publishers.members
            if name in members:
                del members[name]
        if member(db,name) != enabled:
            if enabled:
                group.members[name] = True
            else:
                del group.members[name]
            change = db.Object()
            change.name, change.enabled, change.stamp = name, enabled, int(time.time())
            group.changes.append(change)
        db.check_integrity()
    with Storage(path, readonly=True) as db:
        if member(db,name) != enabled:
            raise RuntimeError("Image membership verification failed")
    print("Verified developer membership",name,enabled)


def inspect_live(db, path):
    """Read one allowlisted level. No drafts, grades, credentials or executable methods."""
    if not isinstance(path,list) or len(path)>6 or any(type(k) is not str for k in path):
        raise ValueError("Invalid course path")
    obj, kind = db, "Image"
    def fields():
        if kind=="Image":
            if "application" in db:
                for component in FIELDS:
                    if component in db.application:
                        yield component,db.application[component],component
            yield "course",db.course,"Course"
            if "offerings" in db:
                yield "offerings",db.offerings,"Offerings"
            yield "developers",db.security.groups.developers.members,"Developers"
        elif kind in ("Offerings","Assignments","Developers"):
            child = {"Offerings":"Course","Assignments":"Assignment","Developers":"bool"}[kind]
            for k in obj:
                yield k,obj[k],child
        elif kind in FIELDS:
            for key in FIELDS[kind]:
                yield key,obj[key],"str"
        elif kind=="Course":
            for k in ("code","term","title","mode"):
                if k in obj:
                    yield k,obj[k],"str"
            yield "assignments",obj.assignments,"Assignments"
            yield "enrollmentCount",len(obj.users),"int"
        elif kind=="Assignment":
            for k in ("title","instructions","due"):
                yield k,obj[k],"str"
    for key in path:
        match = next((item for item in fields() if item[0]==key),None)
        if not match:
            raise PermissionError()
        _,obj,kind = match
    def info(value,label):
        identity = getattr(value,"_id",None)
        return dict(kind=label,identity=identity,text="" if identity else str(value))
    rows = []
    for k,v,label in fields():
        item = info(v,label)
        rows.append(dict(item,key=k,label=k,preview=item["text"][:100]))
    return dict(info(obj,kind),rows=rows,writable=False)


def interact(directory, name, message):
    # The worker sees only the developer's own event, never the session or course store.
    if not UID.fullmatch(name) or (message is not None and type(message) is not dict):
        raise PermissionError()
    if message and "website" in message:
        raise PermissionError()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(15)
        stream.connect(str(Path(directory) / name / "desktop.sock"))
        stream.sendall(json.dumps(message).encode()+b"\n")
        with stream.makefile("rb") as response:
            raw = response.readline(LIMIT+1)
    if not raw or len(raw)>LIMIT:
        raise OSError("Desktop unavailable")
    result = json.loads(raw)
    if not isinstance(result,dict) or set(result) not in ({"view"},{"error"}):
        raise OSError("Invalid Desktop response")
    return result


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("path",type=Path)
    parser.add_argument("operation",choices=("grant","revoke","grant-admin","revoke-admin"))
    parser.add_argument("username")
    args=parser.parse_args()
    # Require a fresh bind when an operator changes privileges on a stopped site.
    import sqlite3
    state = Path(str(args.path)+".security.db")
    if state.exists():
        with sqlite3.connect(state) as sessions:
            sessions.execute("DELETE FROM sessions WHERE name=?", (args.username,))
    if args.operation.endswith("-admin"):
        with Storage(args.path) as db, db.transaction():
            set_administrator(db,args.username,args.operation=="grant-admin")
            db.check_integrity()
    else:
        membership(args.path,args.username,args.operation=="grant")
