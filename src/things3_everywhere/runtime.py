import os

from .adapter import ThingsAppleScriptAdapter
from .safety import WritePolicy
from .service import ThingsService


def live_service(*, read_only=False):
    from .approved_creation import PRODUCTION_READY
    policy = WritePolicy() if read_only else WritePolicy.from_env(os.environ)
    return ThingsService(ThingsAppleScriptAdapter(policy, app_path=os.environ.get("THINGS_APP_PATH")), policy,
                         approved_creation=PRODUCTION_READY and not read_only)

