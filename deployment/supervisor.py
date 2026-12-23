"""Fixed-operation Linux supervisor. Install separately, never in the website container."""
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time

ROOT = Path("/srv/webjects")
STATE = ROOT/"administration"
COPIES = ROOT/"backups"/"managed"
SITE, WORKER = "webjects-course", "webjects-desktop-skremer"
UNITS = (Path("/etc/systemd/system")/(SITE+".service.d")/"50-developer.conf",
         Path("/etc/systemd/system")/(WORKER+".service"))
LOCK = Path("/run/webjects-switch.lock")
NAME = re.compile("[A-Za-z0-9_-]{1,64}")
DIGEST = re.compile("sha256:[0-9a-f]{64}")
HOST = "helpdesk.socs.uoguelph.ca"
# No application code runs as root. The helper sees only the database and a single copy.
COPY = """
import sqlite3,sys
from contextlib import closing
live='/data/course.db'
saved='/copy/course.db'
restore=sys.argv[1]=='restore'
src,dst=(saved,live) if restore else (live,saved)
with closing(sqlite3.connect('file:'+src+'?mode=ro',uri=True)) as source:
    if source.execute('PRAGMA quick_check').fetchone()!=('ok',):
        raise ValueError('Invalid snapshot')
    if restore:
        with closing(sqlite3.connect(live+'.security.db')) as auth, auth:
            auth.execute('DELETE FROM sessions')
            auth.execute('DELETE FROM previews')
    with closing(sqlite3.connect(dst)) as target:
        source.backup(target)
        if target.execute('PRAGMA quick_check').fetchone()!=('ok',):
            raise ValueError('Copy failed')
        if not restore:
            target.execute('PRAGMA journal_mode=DELETE')
"""


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def run(*args, timeout=30):
    return subprocess.run(args, check=True, timeout=timeout, capture_output=True,
                          text=True, stdin=subprocess.DEVNULL).stdout.strip()


def write(path, content):
    temp = path.with_name(path.name+".new-"+secrets.token_hex(6))
    with temp.open("x") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    if path in UNITS:
        temp.chmod(0o644)
    os.replace(temp,path)


def digest(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError("Invalid file")
    result=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576),b""):
            result.update(chunk)
    return result.hexdigest()


def registry():
    releases=json.loads((STATE/"releases.json").read_text())
    if not releases or not all(NAME.fullmatch(k) and DIGEST.fullmatch(v) for k,v in releases.items()):
        raise ValueError("Invalid release catalogue")
    if len(set(releases.values()))!=len(releases):
        raise ValueError("Ambiguous release")
    return releases


def sources():
    folder=STATE/"sources"
    return {p.name:p for p in folder.iterdir() if p.is_file() and not p.is_symlink()
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,56}\.(py|js|css|html|txt)",p.name)
            and p.stat().st_size<=120000 and p.stat().st_uid==0 and not p.stat().st_mode & 0o022}


def source_map():
    return {hashlib.sha256(name.encode()).hexdigest():p for name,p in sources().items()}


def backups():
    result={}
    for meta in sorted(COPIES.glob("*/ready.json"),reverse=True):
        key=meta.parent.name
        if re.fullmatch(r"[0-9]{14}-[0-9a-f]{10}",key):
            result[key]=json.loads(meta.read_text())
    return result


def copy_database(image,folder,restore=False):
    run("/usr/bin/docker","run","--rm","--pull=never","--network=none","--read-only",
        "--cap-drop=ALL","--security-opt=no-new-privileges","--user","65532:65532",
        "-v",str(ROOT/"course")+":/data",
        "-v",str(folder)+":/copy"+(":ro" if restore else ""),
        "--entrypoint","python",image,"-I","-B","-c",COPY,"restore" if restore else "backup",timeout=300)


def snapshot(release,image):
    folder=COPIES/(time.strftime("%Y%m%d%H%M%S",time.gmtime())+"-"+secrets.token_hex(5))
    folder.mkdir(mode=0o700)
    folder.chmod(0o700)
    os.chown(folder,65532,65532)
    try:
        copy_database(image,folder)
    finally:
        os.chown(folder,0,65532)
        folder.chmod(0o750)
    info=dict(id=folder.name,date=stamp(),release=release,image=image,checksum=digest(folder/"course.db"))
    write(folder/"ready.json",json.dumps(info))
    return info


def restore(image,info):
    folder=COPIES/info["id"]
    if digest(folder/"course.db")!=info["checksum"]:
        raise ValueError("Backup integrity check failed")
    copy_database(image,folder,True)


def running():
    ids=run("/usr/bin/docker","inspect","-f","{{.Image}}",SITE,WORKER).splitlines()
    if len(ids)!=2 or ids[0]!=ids[1] or not DIGEST.fullmatch(ids[0]):
        raise ValueError("Inconsistent server release")
    return ids[0]


def start(image):
    run("/usr/bin/systemctl","daemon-reload")
    run("/usr/bin/systemctl","reset-failed",WORKER,SITE)
    run("/usr/bin/systemctl","start",WORKER,SITE,timeout=100)
    for _ in range(25):
        try:
            page=run("/usr/bin/curl","-fsS","--max-time","4","--noproxy","*",
                     "--resolve",HOST+":443:127.0.0.1","https://"+HOST+"/")
            if '<template id="welcome">' in page and running()==image:
                run("/usr/bin/docker","exec",SITE,"python","-B","-c",
                    'from webjects import developer; assert "view" in developer.interact("/bridge","skremer",None)')
                return
        except (ValueError,subprocess.SubprocessError):
            pass
        time.sleep(1)
    raise RuntimeError("Health check failed")


def stop():
    run("/usr/bin/systemctl","stop",SITE,WORKER,timeout=120)


def previous():
    path=STATE/"previous"
    return path.read_text().strip() if path.exists() else ""


def change(action,target,current,releases):
    """Serialized under the same lock as the emergency SSH installer."""
    old=releases[current]
    if running()!=old or registry()!=releases:
        raise ValueError("Refresh the release list")
    if action=="backup":
        return snapshot(current,old)["id"]
    switching=action in {"install","rollback"}
    new=releases[target] if switching else old
    unit_text=[p.read_text() for p in UNITS]
    if any(t.count(old)!=1 for t in unit_text):
        raise ValueError("Unexpected service configuration")
    if switching and run("/usr/bin/docker","image","inspect","-f","{{.Id}}",new)!=new:
        raise ValueError("Missing release")
    selected=backups()[target] if action=="restore" else None
    if selected and (selected["id"]!=target or selected["release"]!=current or selected["image"]!=old):
        raise ValueError("Incompatible backup")
    recovery=None
    try:
        stop()
        if switching or selected:
            recovery=snapshot(current,old)
        if selected:
            restore(old,selected)
        if switching:
            for path,content in zip(UNITS,unit_text):
                write(path,content.replace(old,new))
        start(new)
        if switching:
            write(STATE/"previous",current)
    except Exception:
        stop()
        if switching:
            for path,content in zip(UNITS,unit_text):
                write(path,content)
        if recovery:
            restore(old,recovery)
        start(old)
        return "failed · previous services restored"
    return "completed"


def events():
    # Only systemd's own lifecycle messages, never process output or LDAP logs.
    try:
        lines=run("/usr/bin/journalctl","--no-pager","-o","short-iso","-n","25",
                  "_PID=1","UNIT="+SITE+".service","UNIT="+WORKER+".service",timeout=2)
        return [s[:300] for s in lines.splitlines() if SITE in s or WORKER in s]
    except subprocess.SubprocessError:
        return []


class Supervisor:
    def __init__(self):
        self.lock=threading.Lock()
        self.tickets={}
        self.busy=False

    def audit(self,actor,action,target,result):
        entry=dict(actor=actor,action=action,target=target,result=result,date=stamp())
        with (STATE/"history.jsonl").open("a") as f:
            print(json.dumps(entry),file=f,flush=True)
            os.fsync(f.fileno())

    def execute(self,actor,action,target,current,releases):
        result="failed · check services"
        try:
            with LOCK.open("a") as guard:
                fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
                result=change(action,target,current,releases)
        except Exception as error:
            print("Management operation failed",type(error).__name__,flush=True)
        finally:
            with self.lock:
                self.busy=False
                self.audit(actor,action,target,result)

    def status(self,actor):
        from collections import deque
        releases=registry()
        history=STATE/"history.jsonl"
        rows=[]
        if history.exists():
            with history.open() as f:
                rows=[json.loads(line) for line in reversed(deque(f,30))]
        services=[]
        for unit in (SITE,WORKER):
            state=run("/usr/bin/systemctl","show","-p","ActiveState","--value",unit,timeout=2)
            services.append(dict(name=unit,state=state))
        try:
            image=running()
        except (ValueError,subprocess.SubprocessError):
            image=None
        current=next((k for k,v in releases.items() if v==image),None)
        prior=previous()
        if prior not in releases or prior==current:
            prior=""
        available=[v for v in backups().values() if v["release"]==current and v["image"]==image][:100]
        ticket=secrets.token_hex(24)
        if current and not self.busy:
            self.tickets[actor]=(ticket,time.monotonic()+300,current,releases,prior,{b["id"] for b in available})
        return dict(ticket=ticket,busy=self.busy or not current,release=current or "unrecognized",
                    services=services,logs=events(),history=rows,previous=prior,backups=available,
                    releases=[dict(name=k,digest=v) for k,v in releases.items() if k!=current],
                    sources=[dict(id=k,name=p.name) for k,p in source_map().items()])

    def dispatch(self,data):
        actor,action=data["actor"],data["action"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}",actor):
            raise ValueError()
        if not isinstance(action,str) or not isinstance(data.get("target",""),str):
            raise ValueError()
        if action=="source":
            path=source_map()[data["target"]]
            self.audit(actor,action,path.name,"viewed")
            return dict(name=path.name,text=path.read_text())
        if action=="status":
            return self.status(actor)
        ticket,expires,current,releases,prior,copies=self.tickets.pop(actor)
        if self.busy or expires<time.monotonic() or not secrets.compare_digest(data["ticket"],ticket):
            raise ValueError()
        target=data.get("target","")
        if action=="rollback" and prior and previous()==prior:
            target=prior
        elif not ((action=="install" and target in releases and target!=current)
                  or (action=="restore" and target in copies)
                  or (action in ("backup","restart") and not target)):
            raise ValueError()
        self.audit(actor,action,target,"accepted")
        self.busy=True
        self.tickets.clear()
        threading.Thread(target=self.execute,args=(actor,action,target,current,releases)).start()
        return dict(accepted=True)

    def handle(self,data):
        with self.lock:
            try:
                return self.dispatch(data)
            except (ValueError,KeyError,TypeError,PermissionError):
                return {"error":"Operation unavailable or expired. Refresh and check the selection."}
            except Exception:
                return {"error":"Unable to verify the current server state."}


def trusted_peer(pid,uid):
    # The course and workspace containers share a uid but have distinct PID 1s.
    return uid==65532 and str(pid)==run("/usr/bin/docker","inspect","-f","{{.State.Pid}}",SITE,timeout=2)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        pid,uid,gid=struct.unpack("3i",self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if not trusted_peer(pid,uid):
            return
        line=self.rfile.readline(2049)
        if len(line)>2048 or not line.endswith(b"\n"):
            return
        data=json.loads(line)
        if isinstance(data,dict):
            self.wfile.write(json.dumps(self.server.manager.handle(data)).encode()+b"\n")


def approve(name,image):
    """Operator-only CLI. The browser cannot add or modify the catalogue."""
    if not NAME.fullmatch(name) or not DIGEST.fullmatch(image):
        raise ValueError("Use a release name and full local Docker image ID.")
    with LOCK.open("a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        items=registry()
        if name in items or image in items.values():
            raise ValueError("Release names and images must be unique.")
        if run("/usr/bin/docker","image","inspect","-f","{{.Id}}",image)!=image:
            raise ValueError("Missing release image")
        items[name]=image
        write(STATE/"releases.json",json.dumps(items))


if __name__=="__main__":
    os.umask(0o077)
    if len(sys.argv)>1:
        if len(sys.argv)!=4 or sys.argv[1]!="approve" or os.geteuid()!=0:
            sys.exit("Expected approve RELEASE_NAME sha256:IMAGE_ID as root")
        approve(*sys.argv[2:])
        sys.exit(0)
    path=ROOT/"bridge"/"administration.sock"
    if path.is_socket():
        path.unlink()
    with socketserver.UnixStreamServer(str(path),Handler) as server:
        server.manager=Supervisor()
        os.chown(path,0,65532)
        path.chmod(0o660)
        server.serve_forever()
