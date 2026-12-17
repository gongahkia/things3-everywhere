"""Errors contain fixed diagnostics, never raw subprocess output or task text."""


class BridgeError(Exception):
    def __init__(self, code: str, message: str, *, outcome: str = "not_attempted", affected_id=None,
                 verification_stage=None, verification_code=None, creation_acknowledged=None,
                 content_verified=None, destination_verified=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.outcome = outcome
        self.affected_id = affected_id
        self.verification_stage = verification_stage
        self.verification_code = verification_code
        self.creation_acknowledged = creation_acknowledged
        self.content_verified = content_verified
        self.destination_verified = destination_verified

    def public(self) -> dict:
        result = {"code": self.code, "message": self.message,
                  "outcome": self.outcome, "retry_safe": False}
        if self.affected_id is not None:
            result["id"] = self.affected_id
        if self.verification_stage is not None:
            result["verification_stage"] = self.verification_stage
            result["verification_code"] = self.verification_code
        if self.creation_acknowledged is not None:
            result.update(creation_acknowledged=self.creation_acknowledged,
                          content_verified=self.content_verified, destination_verified=self.destination_verified)
        if recovery(self.code):
            result["recovery"] = recovery(self.code)
        return result


def unexpected_error() -> BridgeError:
    return BridgeError("INTERNAL_ERROR", "The operation failed. No automatic retry was made.",
                       outcome="unknown")



def recovery(code):
    if code in {'SESSION_EXPIRED', 'SESSION_CONSUMED', 'SESSION_INSTANCE_MISMATCH',
                'SESSION_UNKNOWN', 'SESSION_UNAVAILABLE', 'SESSION_HANDLE_INVALID'}:
        return ('Stop this handoff. Do not retry or reconstruct its snapshot. Check server info; '
                'a new baseline needs user authorization and new explicit reveal approval. '
                'Instance mismatch alone does not prove a restart.')
    return {
        'APP_NOT_FOUND': 'Install/open Things on macOS or check THINGS_APP_PATH; no database fallback.',
        'PERMISSION_DENIED': 'Review Automation permission for the launching app to control Things.',
        'PERMISSION_EXPIRED': 'Request a fresh session grant or use per-operation confirmation in Interactive mode.',
        'PERMISSION_SCOPE': 'Check things_server_info and request only the needed capability within the startup scope.',
        'APPROVAL_UNAVAILABLE': 'Use a client with a trusted form UI or configure an explicit local session scope.',
        'CALLBACK_UNAVAILABLE': 'Check things_server_info, repair the helper and reconnect, or explicitly choose HTTP callbacks.',
        'TIMEOUT': 'Inspect Things before any deliberate retry; an uncertain write remains uncertain.',
        'ITEM_KIND_UNSUPPORTED': 'Target is outside the supported guarded collections or classes; do not bypass the guard.',
        'TASK_LOOKUP_AMBIGUOUS': 'Stop and inspect the exact target; do not substitute a title or recreate a session.',
        'NOT_FOUND': 'Inspect the exact stable ID manually; disappearance does not establish completion.',
    }.get(code)
