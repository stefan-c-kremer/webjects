"""Narrow authenticated desktop to supervisor protocol. No shell or file access."""
import json
from pathlib import Path
import re
import socket

LIMIT = 1024*1024
ACTIONS = {"status","source","backup","restore","restart","install","rollback"}


def request(directory, actor, operation):
    if type(operation)!=dict or type(operation.get("action"))!=str or operation["action"] not in ACTIONS:
        raise ValueError("Unknown server operation.")
    action = operation["action"]
    keys = {"action"}
    if action in {"source","restore","install"}:
        keys.add("target")
    if action not in {"status","source"}:
        keys.add("ticket")
    if set(operation)!=keys or any(type(v)!=str or not re.fullmatch("[A-Za-z0-9_-]{1,96}",v)
                                   for v in operation.values()):
        raise ValueError("Invalid server operation.")
    try:
        with socket.socket(socket.AF_UNIX) as link:
            link.settimeout(6)
            link.connect(str(Path(directory)/"administration.sock"))
            link.sendall(json.dumps(dict(actor=actor,**operation)).encode()+b"\n")
            with link.makefile("rb") as stream:
                line = stream.readline(LIMIT+1)
            if not line.endswith(b"\n") or len(line)>LIMIT:
                raise OSError()
            result = json.loads(line)
            if type(result)!=dict:
                raise OSError()
    except (ValueError,OSError):
        raise ValueError("Management service unavailable. Check its installation and connection.") from None
    if "error" in result:
        raise ValueError(result["error"])
    return result
