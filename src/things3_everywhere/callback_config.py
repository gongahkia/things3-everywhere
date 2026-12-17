"""Select the local Things callback route before any write attempt."""

from dataclasses import dataclass
from pathlib import Path
import plistlib
import subprocess

from .errors import BridgeError


BUNDLE_ID = 'local.things3everywhere.callback'
SCHEME = 'things3everywhere-callback'
EXECUTABLE = 'things3e-callback'
PROTOCOL = '1'


def default_bundle():
    return Path.home() / 'Applications/Things3Everywhere Callback.app'


def helper_issue(bundle, *, run=subprocess.run):
    if not bundle.is_absolute() or bundle.suffix != '.app':
        return 'INVALID_CALLBACK_APP_PATH'
    try:
        with (bundle / 'Contents/Info.plist').open('rb') as stream:
            info = plistlib.load(stream)
    except FileNotFoundError:
        return 'CALLBACK_APP_MISSING'
    except (OSError, ValueError, plistlib.InvalidFileException):
        return 'CALLBACK_APP_INCOMPATIBLE'
    if (not isinstance(info, dict) or info.get('CFBundleIdentifier') != BUNDLE_ID
            or info.get('CFBundlePackageType') != 'APPL'
            or info.get('CFBundleExecutable') != EXECUTABLE
            or info.get('CFBundleVersion') != PROTOCOL
            or info.get('LSBackgroundOnly') is not True or info.get('LSUIElement', False)
            or info.get('CFBundleURLTypes') != [
                {'CFBundleTypeRole': 'Viewer', 'CFBundleURLName': BUNDLE_ID, 'CFBundleURLSchemes': [SCHEME]}]):
        return 'CALLBACK_APP_INCOMPATIBLE'
    try:
        status = run([str(bundle / 'Contents/MacOS' / EXECUTABLE), '--check'],
                     timeout=3, capture_output=True, check=False)
        if status.returncode or status.stdout.strip() != b'ready':
            return 'CALLBACK_APP_NOT_REGISTERED'
    except (OSError, subprocess.SubprocessError):
        return 'CALLBACK_APP_NOT_RUNNABLE'
    return None


@dataclass(frozen=True)
class CallbackConfig:
    route: str
    bundle: Path | None = None
    issue: str | None = None

    @classmethod
    def from_env(cls, env):
        mode = env.get('THINGS_CALLBACK_MODE', 'app')
        override = env.get('THINGS_CALLBACK_APP')
        if mode == 'http' and override is None:
            return cls('http')
        if mode != 'app':
            return cls('unavailable', issue='INVALID_CALLBACK_MODE')
        bundle = Path(override) if override is not None else default_bundle()
        issue = helper_issue(bundle)
        return cls('app' if issue is None else 'unavailable', bundle, issue)

    def status(self):
        return {'route': self.route, 'issue': self.issue, 'app_protocol': PROTOCOL if self.route == 'app' else None,
                'recovery': ('Install or repair the callback app and restart the MCP, or explicitly configure '
                             'THINGS_CALLBACK_MODE=http to use the browser callback.') if self.issue else None}

    def receiver(self, **options):
        if self.route == 'app':
            from .app_callbacks import AppCallbacks
            return AppCallbacks(self.bundle, **options)
        if self.route == 'http':
            from .url_creation import LoopbackCallbacks
            return LoopbackCallbacks(**options)
        raise BridgeError('CALLBACK_UNAVAILABLE', self.status()['recovery'])
