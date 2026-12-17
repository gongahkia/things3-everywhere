import os

from .adapter import ThingsAppleScriptAdapter
from .safety import WritePolicy
from .service import ThingsService


def live_service(*, read_only=False, mcp=False):
    from .approved_creation import PRODUCTION_READY
    from .callback_config import CallbackConfig
    if mcp and not read_only:
        from .permissions import SessionPolicy
        policy = SessionPolicy(os.environ)
    else:
        policy = WritePolicy() if read_only else WritePolicy.from_env(os.environ)
    callback = CallbackConfig.from_env(os.environ) if (mcp or policy.enabled) else None
    return ThingsService(ThingsAppleScriptAdapter(policy, app_path=os.environ.get("THINGS_APP_PATH"),
                                                 callback_config=callback), policy,
                         approved_creation=PRODUCTION_READY and not read_only)

