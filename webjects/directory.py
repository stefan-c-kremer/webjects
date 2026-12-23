"""Course-only LDAP adapter. No credentials are stored in a Webjects image."""
import hashlib
import os
import sqlite3
from contextlib import contextmanager, suppress
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
import re
import secrets
import time

LDAP_URI = "ldaps://directory.uoguelph.ca:636"
BASE_DN = "ou=People,o=uoguelph.ca"
SYSTEM_CA = Path("/etc/ssl/certs/ca-certificates.crt")
COOKIE = "__Host-WebjectsCourse"
COOKIE_FLAGS = "; Path=/; Secure; HttpOnly; SameSite=Strict"
UID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")


class DirectoryUnavailable(Exception):
    pass


class TryLater(Exception):
    pass


class UniversityDirectory:
    def __init__(self, ca_file=SYSTEM_CA):
        import ldap
        import ldap.dn
        self.ldap = ldap
        self.ca_file = str(Path(ca_file).resolve(strict=True))

    @contextmanager
    def connection(self):
        ldap = self.ldap
        conn = ldap.initialize(LDAP_URI)
        try:
            conn.protocol_version = ldap.VERSION3
            conn.set_option(ldap.OPT_REFERRALS, 0)
            conn.set_option(ldap.OPT_NETWORK_TIMEOUT, 6)
            conn.set_option(ldap.OPT_TIMEOUT, 8)
            conn.set_option(ldap.OPT_X_TLS_CACERTFILE, self.ca_file)
            conn.set_option(ldap.OPT_X_TLS_REQUIRE_CERT, ldap.OPT_X_TLS_DEMAND)
            conn.set_option(ldap.OPT_X_TLS_NEWCTX, 0)
            yield conn
        finally:
            with suppress(ldap.LDAPError):
                conn.unbind_s()

    def verify(self, name, password):
        if not UID.fullmatch(name) or not password:
            return False
        try:
            with self.connection() as conn:
                dn = "uid=" + self.ldap.dn.escape_dn_chars(name) + "," + BASE_DN
                conn.simple_bind_s(dn, password)
            return True
        except self.ldap.INVALID_CREDENTIALS:
            return False
        except (self.ldap.LDAPError, OSError, ValueError):
            raise DirectoryUnavailable() from None


class CourseSessions:
    """Private, disposable state beside the roster. Only token digests reach disk."""
    def __init__(self, directory, path, budget, scope):
        self.directory = directory
        self.path = Path(str(path) + ".security.db")
        self.budget = budget
        if budget < 1:
            raise ValueError("Choose a positive directory request limit.")
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600))
        self.path.chmod(0o600)
        with self.store() as db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (key TEXT PRIMARY KEY, name TEXT, seen REAL, issued REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS previews (key TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS events (stamp REAL, name TEXT, outcome TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS attempts (name TEXT, stamp REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS context (scope TEXT PRIMARY KEY)")
            if not db.execute("SELECT 1 FROM context WHERE scope=?", (scope,)).fetchone():
                db.execute("DELETE FROM sessions")
                db.execute("DELETE FROM context")
                db.execute("INSERT INTO context VALUES (?)",(scope,))
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON attempts(stamp)")

    @contextmanager
    def store(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def record(self, db, name, outcome):
        now = time.time()
        db.execute("DELETE FROM events WHERE stamp<?", (now - 7*86400,))
        db.execute("INSERT INTO events VALUES (?,?,?)", (now, name, outcome))

    def token(self, env):
        cookies = SimpleCookie()
        try:
            cookies.load(env.get("HTTP_COOKIE", ""))
        except CookieError:
            return ""
        raw = cookies[COOKIE].value if COOKIE in cookies else ""
        return hashlib.sha256(raw.encode()).hexdigest()

    def preview(self, env, enabled=None):
        key = self.token(env)
        with self.store() as db:
            if enabled is True:
                db.execute("INSERT OR IGNORE INTO previews VALUES (?)",(key,))
            elif enabled is False:
                db.execute("DELETE FROM previews WHERE key=?",(key,))
            return bool(db.execute("SELECT 1 FROM previews WHERE key=?",(key,)).fetchone())

    def forget(self, token, headers):
        with self.store() as db:
            row = db.execute("SELECT name FROM sessions WHERE key=?", (token,)).fetchone()
            if row:
                self.record(db,row[0],"logout")
            db.execute("DELETE FROM sessions WHERE key=?", (token,))
        headers.append(("Set-Cookie", COOKIE + "=; Max-Age=0" + COOKIE_FLAGS))

    def revoke(self, name):
        with self.store() as db:
            self.record(db,name,"revoked")
            db.execute("DELETE FROM sessions WHERE name=?", (name,))

    def verify(self, data, enrolled):
        name, password = data.get("username"), data.pop("password", None)
        if not isinstance(name, str) or not isinstance(password, str):
            return None
        name = name.strip().lower()
        if not UID.fullmatch(name) or not 0 < len(password) <= 1024 or "\x00" in password:
            return None
        if not enrolled(name):
            return None
        with self.store() as db:
            now = time.time()
            db.execute("DELETE FROM attempts WHERE stamp<=?", (now - 60,))
            total, personal = db.execute("SELECT count(*), sum(name=?) FROM attempts", (name,)).fetchone()
            if total >= self.budget or (personal or 0) >= 5:
                raise TryLater()
            db.execute("INSERT INTO attempts VALUES (?,?)", (name, now))
        # Never hold a storage lock during the network operation.
        try:
            if self.directory.verify(name, password):
                return name
        except DirectoryUnavailable:
            with self.store() as db:
                self.record(db,name,"unavailable")
            raise
        with self.store() as db:
            self.record(db,name,"rejected")
        return None

    def authenticate(self, env, headers, login=None, *, touch=True):
        key = self.token(env)
        with self.store() as db:
            now = time.time()
            db.execute("DELETE FROM sessions WHERE seen<=? OR issued<=? OR seen>?", (now-1800, now-28800, now))
            db.execute("DELETE FROM previews WHERE key NOT IN (SELECT key FROM sessions)")
            if login:
                db.execute("DELETE FROM sessions WHERE key=?", (key,))
                self.record(db,login,"login")
                raw = secrets.token_urlsafe(32)
                key = hashlib.sha256(raw.encode()).hexdigest()
                db.execute("INSERT INTO sessions VALUES (?,?,?,?)", (key,login,now,now))
                headers.append(("Set-Cookie", COOKIE + "=" + raw + COOKIE_FLAGS))
            row = db.execute("SELECT name,seen,issued FROM sessions WHERE key=?", (key,)).fetchone()
            if not row:
                return None, None
            name, seen, issued = row
            if touch:
                seen = now
                db.execute("UPDATE sessions SET seen=? WHERE key=?", (seen,key))
            return name, dict(remaining=int(min(seen+1800, issued+28800)-now),
                              absolute=int(issued+28800-now))
