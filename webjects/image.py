"""Private working databases and local approval files."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import Storage

BOOTSTRAP = Path(__file__).resolve().parents[1] / "images" / "bootstrap"


def write_json(path, data):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def approvals(path):
    return path.with_suffix(".approvals.json")


def initialize(folder):
    from .portable import import_image
    return import_image(folder, BOOTSTRAP)


def connect(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    pins = json.loads(approvals(path).read_text())
    db = Storage(path, trusted_methods=pins)
    try:
        if db.format_version != 1 or "system" not in db or "browser" not in db:
            raise ValueError("Expected a Webjects v1 working image. Preserve this folder and use a fresh one.")
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def image_lock(folder, *, exclusive=False):
    """Keep a running desktop's directory stable across local launchers."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Close other Webjects launchers using this copy and try again.") from None
        yield
    finally:
        os.close(fd)
