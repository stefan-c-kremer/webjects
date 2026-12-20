"""Bridge between the trusted local image and its Python workspace."""
from contextvars import ContextVar
from pathlib import Path
import sys

# Prefer the bundled release dependency. The development tree uses a sibling checkout.
_checkout = Path(__file__).resolve().parents[2] / "pyrsisto-repo"
if not (Path(__file__).resolve().parents[1] / "pyrsisto").is_dir() and (_checkout / "pyrsisto").is_dir():
    sys.path.insert(0, str(_checkout))

from pyrsisto import Storage
from pyrsisto import _Dict

_current = ContextVar("webjects_interaction")


def children(parent):
    """Enumerate stored instance fields in insertion order, excluding metadata."""
    widget = parent._store.classes.Webject
    for key in _Dict(parent._store, parent._id):
        if not key.startswith("_"):
            child = getattr(parent, key)
            if isinstance(child, widget):
                yield key, child


def evaluate(mode):
    """Entry point used by the Workspace's two stored button handlers."""
    ctx = _current.get()
    return ctx.db.system.evaluate(ctx, mode)


def __getattr__(name):
    if name in {"event", "interaction"}:
        return getattr(_current.get(), name)
    raise AttributeError(name)
