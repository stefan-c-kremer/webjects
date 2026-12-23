"""Persistent account graph and Pyrsisto grants for the trusted desktop."""
import hashlib
from pathlib import Path

from pyrsisto.access import grant, set_groups
from .image import approvals, write_json

GROUPS = ("owners", "developers", "editors", "users", "anonymous")
# Shipped four-space and two-space Workspace evaluators.
STOCK_EVALUATORS = {
    "5157205958a968af8dba4acf71b3c05750826b0c951fe5168ef92808b11d0c7e",
    "be4c439f173fc6dfe4dabdb8bbb2afaa4e2f57c18760facffece9ba612a84ca8",
}


def pending(db):
    return bool(db._db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                               "AND name='webjects_activation'").fetchone())


def claimed(db):
    table = db._db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                           "AND name='webjects_passwords'").fetchone()
    if bool(table) != ("security" in db):
        raise ValueError("Incomplete security state. Restore the private backup.")
    if not table:
        return False
    if db.security.version != 1 or db.security.claimed is not True:
        raise ValueError("Invalid security state. Owner setup is locked.")
    return True


def add_user(db, name, verifier, group):
    security = db.security
    if name in security.users or group not in GROUPS[:-1]:
        raise ValueError("Choose a unique username and a valid group.")
    user = db.classes.User()
    user.username = name
    user.enabled = True
    security.users[name] = user
    security.groups[group].members[name] = user
    set_groups(db, name, [group])
    db._db.execute("INSERT INTO webjects_passwords VALUES (?, ?)", (user._id, verifier))
    return user


def provision(db, path, name, verifier):
    """Called in one transaction. Never replace existing objects or service data."""
    if pending(db) or claimed(db) or "User" in db.classes or "Group" in db.classes:
        raise ValueError("Security objects already exist")
    for table in ("credentials", "members", "grants"):
        if db._db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            raise ValueError("Review existing service data before enabling image accounts")
    db._db.execute("""CREATE TABLE webjects_passwords (
        account TEXT PRIMARY KEY REFERENCES pyrsist_nodes(id),
        verifier BLOB NOT NULL CHECK(length(verifier)=48))""")
    db.classes.User = db.Class("User")
    db.classes.Group = db.Class("Group")
    db.security = db.Object()
    security = db.security
    security.version = 1
    security.claimed = True
    security.users = db.Dict()
    security.groups = db.Object()
    for role in GROUPS:
        group = db.classes.Group()
        group.name = role
        group.members = db.Dict()
        security.groups[role] = group
    security.principalOwner = add_user(db, name, verifier, "owners")
    security.manager = Path(__file__).with_name("manager.html").read_text()
    grant(db, db, "read", group="owners")
    for obj in (db.desktop, db.desktop.workspace, security):
        grant(db, obj, "write", group="owners")

    # Upgrade only the shipped method, preserving user-authored evaluators.
    source = db.system.evaluate.source
    if hashlib.sha256(source.encode()).hexdigest() in STOCK_EVALUATORS:
        if db.system.evaluate.digest not in db._trusted_methods:
            raise PermissionError("The original evaluator must be approved")
        db.system.evaluate = db.Method(source.replace(
            "namespace = dict(db=db,", "namespace = dict(security=db.security, currentUser=ctx.user, db=db,"))
        # Keep the old pin too so a failed database commit can still open the previous image.
        write_json(approvals(path), sorted(db._trusted_methods))
    db.check_integrity()


def permitted(db, name, node, write):
    # Same direct and inherited grant semantics as Pyrsisto's service.
    return bool(db._db.execute("""
        SELECT 1 FROM grants WHERE node=? AND writable>=? AND
        (subject=? OR subject IN (SELECT 'g:' || team FROM members WHERE user=?))
        LIMIT 1""", (node._id, int(write), "u:" + name, name)).fetchone())


def authorized(db, name, account, *, manage=False):
    if not claimed(db) or name not in db.security.users:
        return False
    user = db.security.users[name]
    owners = db.security.groups.owners.members
    return (user.enabled is True and user.username == name and user._id == account
            and name in owners and owners[name]._id == account
            and db._db.execute("SELECT 1 FROM members WHERE user=? AND team='owners'",
                               (name,)).fetchone() is not None
            and permitted(db, name, db, False)
            and permitted(db, name, db.desktop, True)
            and permitted(db, name, db.desktop.workspace, True)
            and (not manage or permitted(db, name, db.security, True)))


def accounts(db, actor):
    security = db.security
    return [dict(username=name, current=name == actor, enabled=security.users[name].enabled,
                 principal=security.users[name]._id == security.principalOwner._id,
                 groups=[g for g in security.groups if name in security.groups[g].members])
            for name in security.users]


def strip_accounts(snapshot):
    """Remove private account state from a disposable export copy only."""
    if not claimed(snapshot):
        raise ValueError("Expected a claimed image")
    sql = snapshot._db
    expected = {("root", "g:owners", 0), (snapshot.security._id, "g:owners", 1),
                (snapshot.desktop._id, "g:owners", 1), (snapshot.desktop.workspace._id, "g:owners", 1)}
    if set(sql.execute("SELECT node, subject, writable FROM grants")) != expected:
        raise ValueError("Custom access grants require a reviewed export policy")
    sql.execute("DROP TABLE webjects_passwords")
    sql.execute("DELETE FROM members")
    sql.execute("DELETE FROM grants")
    # Pyrsisto refuses removal if application objects link into the private tree.
    snapshot.delete("security", recursive=True)
    snapshot.classes.delete("User", recursive=True)
    snapshot.classes.delete("Group", recursive=True)
    source = snapshot.system.evaluate.source.replace(
        "namespace = dict(security=db.security, currentUser=ctx.user, db=db,", "namespace = dict(db=db,")
    if hashlib.sha256(source.encode()).hexdigest() in STOCK_EVALUATORS:
        snapshot.system.evaluate = snapshot.Method(source)
