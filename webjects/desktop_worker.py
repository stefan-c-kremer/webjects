"""One trusted developer per isolated worker container. No network or course mounts."""
import json
import os
from pathlib import Path
import socketserver
import sys
import traceback
from types import SimpleNamespace

from .developer import STARTER, LIMIT, UID
from .portable import import_image
from .runtime import handle
from . import Storage, welcome


def serve(name, folder, directory):
    if not UID.fullmatch(name):
        raise ValueError("Invalid workspace identity")
    os.umask(0o077)
    image = folder / "desktop.db"
    if not folder.exists():
        import_image(folder, STARTER)
    with Storage(image) as db, db.transaction():
        for component in welcome.FIELDS:
            welcome.ensure_component(db,component)
    address = directory / "desktop.sock"
    if address.is_socket():
        address.unlink()

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(10)
            try:
                payload = json.loads(self.rfile.readline(LIMIT))
                result = dict(view=handle(image,payload,workspace_user=SimpleNamespace(username=name)))
                data = json.dumps(result,allow_nan=False).encode()
                if len(data)>LIMIT-1:
                    raise ValueError("Desktop response too large")
            except BaseException:
                data = json.dumps(dict(error=traceback.format_exc()[-8192:])).encode()
            self.wfile.write(data+b"\n")

    with socketserver.UnixStreamServer(str(address),Handler) as server:
        server.serve_forever()


if __name__=="__main__":
    serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
