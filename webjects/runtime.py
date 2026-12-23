"""Local image host. The image supplies its own rendering and dispatch policy."""
import json
import traceback
from types import SimpleNamespace

from . import Storage, _current
from .image import connect, approvals, write_json
from .security import authorized, claimed


def handle(path, message, identity=None, *, workspace_user=None):
    with connect(path) as db:
        before = set(db._trusted_methods)
        with Storage(trusted_methods=before) as snapshot:
            db._db.backup(snapshot._db)
            ctx = SimpleNamespace(db=db, interaction=snapshot.desktop, message=message,
                                  event=None, editing=False)
            token = _current.set(ctx)
            try:
                with db.transaction():
                    ctx.user = workspace_user
                    if claimed(db) or identity is not None:
                        if not identity or not authorized(db, *identity):
                            raise PermissionError("Desktop access denied")
                        ctx.user = db.security.users[identity[0]]
                    view = db.system.respond(ctx)
                    json.dumps(view, allow_nan=False)
                    after = set(db._trusted_methods)
                    if after != before:
                        if not message or message.get("approve") is not True:
                            raise PermissionError("Method edits rolled back. Review the source, "
                                                  "enable Trust method edits and run it again.")
                        write_json(approvals(path), sorted(after))
                return view
            finally:
                _current.reset(token)


def worker(path, pipe):
    """The worker alone opens the store and runs trusted developer Python."""
    with pipe:
        while True:
            try:
                identity, message = json.loads(pipe.recv_bytes())
            except EOFError:
                break
            try:
                result = {"view": handle(path, message, identity)}
            except BaseException:
                result = {"error": traceback.format_exc()}
            pipe.send_bytes(json.dumps(result).encode())
