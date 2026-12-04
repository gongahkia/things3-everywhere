"""Administrative credential fixtures for the loopback HTTPS experiment."""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re
from secrets import token_urlsafe

from .command_intent import identifier, timestamp
from .sqlite_budget import connect


_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class Principal:
    role: str
    library_id: str
    subject: str
    source_id: str | None = None
    epoch: str | None = None
    producer_kind: str | None = None
    grant_id: str | None = None
    operations: tuple[str, ...] = ()

    def __post_init__(self):
        identifier(self.library_id, "library")
        identifier(self.subject, "subject")
        if self.role == "client":
            identifier(self.grant_id, "grant")
            if self.source_id is not None or self.epoch is not None or self.producer_kind is not None:
                raise ValueError("Clients cannot carry an observation binding.")
            if any(operation not in ("create_task", "update_task", "complete_task") for operation in self.operations):
                raise ValueError("Unsupported fixture operation permission.")
        elif self.role in ("agent", "observer"):
            identifier(self.source_id, "source")
            identifier(self.epoch, "epoch")
            if self.producer_kind not in ("synthetic", "shortcuts", "applescript", "sqlite"):
                raise ValueError("An observation binding requires a producer kind.")
            if self.grant_id is not None or self.operations:
                raise ValueError("Only a client can carry a command submission grant.")
        else:
            raise ValueError("Unsupported fixture role.")


class CredentialStore:
    def __init__(self, path):
        self.path = path
        with closing(connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS credentials (
                digest TEXT PRIMARY KEY NOT NULL,
                binding TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0,1))
            )""")

    @staticmethod
    def _digest(token):
        return sha256(token.encode("ascii")).hexdigest()

    def issue(self, principal: Principal, *, expires_at):
        token = token_urlsafe(32)
        with closing(connect(self.path)) as db, db:
            db.execute("INSERT INTO credentials VALUES (?,?,?,0)",
                       (self._digest(token), json.dumps(asdict(principal)), timestamp(expires_at)))
        return token

    def revoke(self, token):
        if not _TOKEN.fullmatch(token):
            return
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE credentials SET revoked=1 WHERE digest=?", (self._digest(token),))

    def authenticate(self, headers, *, now):
        with self.session(headers, now=now) as (principal, _):
            return principal

    @contextmanager
    def session(self, headers, *, now):
        if len(headers) != 1:
            yield None, None
            return
        scheme, _, token = headers[0].partition(" ")
        if scheme.lower() != "bearer" or not _TOKEN.fullmatch(token):
            yield None, None
            return
        with closing(connect(self.path)) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT binding, expires_at FROM credentials WHERE digest=? AND expires_at>? AND revoked=0",
                             (self._digest(token), now)).fetchone()
            yield (Principal(**json.loads(row[0])), row[1]) if row is not None else (None, None)
