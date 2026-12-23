"""Local launch capability and ephemeral sessions for image accounts."""
import hashlib
import secrets
import shutil
import sqlite3
import time
from contextlib import closing

from .image import approvals, connect
from .security import accounts, add_user, authorized, claimed, pending, provision


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1,
                          maxmem=256 * 1024**2, dklen=32)


def username_error(username):
    if (not isinstance(username, str) or not username.strip() or
            len(username) > 64 or not username.isprintable()):
        return "Enter a username of 1 to 64 printable characters."


def validate(username, password):
    error = username_error(username)
    if error:
        return error
    return password_error(password)


def password_error(password):
    if not isinstance(password, str) or not 15 <= len(password) <= 256:
        return "Use 15 to 256 characters."


def make_verifier(password):
    salt = secrets.token_bytes(16)
    return salt + derive(password, salt)


def migrate(path):
    legacy = path.with_suffix(".owner")
    if not legacy.exists():
        return
    if legacy.is_symlink():
        raise ValueError("Expected a regular owner file")
    data = legacy.read_bytes()
    name = data[48:].decode() if len(data) > 48 else "owner"
    if len(data) < 48 or name != name.strip() or username_error(name):
        raise ValueError("Invalid legacy owner record")
    with connect(path) as db:
        if claimed(db):
            raise ValueError("Conflicting owner file and claimed database. Check the private backup.")
        backup = path.parent / ".pre-security"
        backup.mkdir(mode=0o700)
        shutil.copyfile(legacy, backup / legacy.name)
        shutil.copyfile(approvals(path), backup / approvals(path).name)
        with closing(sqlite3.connect(backup / path.name)) as copy:
            db._db.backup(copy)
        for file in backup.iterdir():
            file.chmod(0o600)
        with db.transaction():
            provision(db, path, name, data[:48])
            user_id = db.security.principalOwner._id
    # Verify the committed record through a fresh connection before retiring the file.
    with connect(path) as db:
        stored = verifier_for(db, name)
        if (not authorized(db, name, user_id, manage=True) or not stored
                or not secrets.compare_digest(stored, data[:48])):
            raise ValueError("Account migration verification failed")
    if legacy.read_bytes() != data:
        raise ValueError("Owner file changed during migration")
    legacy.unlink()


def verifier_for(db, name):
    if name in db.security.users:
        row = db._db.execute("SELECT verifier FROM webjects_passwords WHERE account=?",
                             (db.security.users[name]._id,)).fetchone()
        if row:
            return row[0]


class Owner:
    def __init__(self, database):
        self.path = database
        migrate(database)
        self.launch = secrets.token_urlsafe(32)
        self.sessions = {}
        self.failures = 0
        self.retry_at = 0

    def configured(self):
        with connect(self.path) as db:
            return claimed(db)

    def status(self):
        with connect(self.path) as db:
            if pending(db):
                return "activate"
            return "login" if claimed(db) else "setup"

    def activate(self, username, password, temporary):
        if time.monotonic() < self.retry_at:
            return 429, "Wait a moment before trying again."
        error = validate(username, password) or password_error(temporary)
        if error:
            return 400, error
        if password == temporary:
            return 400, "Choose a different permanent password."
        name = username.strip()
        with connect(self.path) as db, db.transaction():
            if not pending(db) or claimed(db):
                return 409, "This image is not awaiting activation."
            row = db._db.execute("SELECT verifier, expires FROM webjects_activation").fetchone()
            if not row or time.time() >= row[1]:
                return 403, "Transfer expired. Ask for a new private export."
            verifier = row[0]
            if not secrets.compare_digest(derive(temporary, verifier[:16]), verifier[16:]):
                return self.failed()
            db._db.execute("DROP TABLE webjects_activation")
            provision(db, self.path, name, make_verifier(password))
            account = db.security.principalOwner._id
        self.failures = 0
        return self.issue_session(name, account)

    def login(self, username, password):
        if time.monotonic() < self.retry_at:
            return 429, "Wait a moment before trying again."
        error = validate(username, password)
        if error:
            return 400, error
        name = username.strip()
        with connect(self.path) as db:
            if not claimed(db):
                return 403, "Owner setup required."
            record = verifier_for(db, name)
            data = record or bytes(48)
            if secrets.compare_digest(derive(password, data[:16]), data[16:]) and record:
                account = db.security.users[name]._id
                if authorized(db, name, account):
                    self.failures = 0
                    return self.issue_session(name, account)
        return self.failed()

    def failed(self):
        self.failures += 1
        self.retry_at = time.monotonic() + 2 ** min(5, self.failures - 1)
        return 403, "Incorrect credentials or desktop access denied."

    def issue_session(self, name, account):
        session = secrets.token_urlsafe(32)
        self.sessions[session] = (time.monotonic(), name, account)
        return 200, session

    def setup(self, username, password):
        error = validate(username, password)
        if error:
            return 400, error
        name = username.strip()
        with connect(self.path) as db, db.transaction():
            if pending(db) or claimed(db):
                return 409, "Already configured. Reload to sign in."
            provision(db, self.path, name, make_verifier(password))
            account = db.security.principalOwner._id
        return self.issue_session(name, account)

    def active(self, session):
        now = time.monotonic()
        self.sessions = {k: v for k, v in self.sessions.items() if now - v[0] < 900}
        if session not in self.sessions:
            return False
        _, name, account = self.sessions[session]
        with connect(self.path) as db:
            if not authorized(db, name, account):
                del self.sessions[session]
                return False
        self.sessions[session] = (now, name, account)
        return True

    def manage(self, session, payload):
        _, actor, account = self.sessions[session]
        with connect(self.path) as db, db.transaction():
            if not authorized(db, actor, account, manage=True):
                raise PermissionError()
            if payload is None:
                return accounts(db, actor)
            if not isinstance(payload, dict):
                raise ValueError("Invalid account request")
            name = payload.get("username")
            if payload.get("action") == "create":
                password = payload.get("password")
                error = validate(name, password)
                if error:
                    raise ValueError(error)
                add_user(db, name.strip(), make_verifier(password), payload.get("group"))
            elif payload.get("action") in ("disable", "enable") and isinstance(name, str):
                if name not in db.security.users:
                    raise ValueError("Unknown user")
                target = db.security.users[name]
                if name == actor or target._id == db.security.principalOwner._id:
                    raise ValueError("Cannot disable yourself or the principal owner.")
                target.enabled = payload["action"] == "enable"
                self.sessions = {k: v for k, v in self.sessions.items() if v[1] != name}
            else:
                raise ValueError("Invalid account request")
            return accounts(db, actor)
