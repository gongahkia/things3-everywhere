"""Optional monotonic deadline for local SQLite work."""

from contextlib import contextmanager
from contextvars import ContextVar
import sqlite3
from time import monotonic


_deadline = ContextVar("sqlite_deadline", default=None)


@contextmanager
def sqlite_deadline(deadline):
    token = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def check_budget():
    deadline = _deadline.get()
    if deadline is not None and monotonic() >= deadline:
        raise sqlite3.OperationalError("SQLite work deadline expired.")


def connect(path, **options):
    deadline = _deadline.get()
    if deadline is not None:
        check_budget()
        options["timeout"] = min(5, max(0, deadline - monotonic()))
    db = sqlite3.connect(path, **options)
    if deadline is not None:
        db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
    return db
