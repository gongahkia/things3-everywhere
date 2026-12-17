"""Build and register the optional, windowless Things callback app."""

import argparse
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from things3_everywhere.callback_config import BUNDLE_ID, EXECUTABLE, default_bundle, helper_issue


def register(app):
    subprocess.run(['/usr/bin/open', '-g', str(app)], check=True)
    issue = helper_issue(app)
    if issue:
        raise OSError(issue)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repair', action='store_true', help='Replace a recognized but incompatible helper.')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        sys.exit('The callback app requires macOS and the Swift command line tools.')
    source = Path(__file__).with_name('callback_app')
    app = default_bundle()
    applications = app.parent
    applications.mkdir(exist_ok=True)
    if app.is_symlink():
        sys.exit(f'{app} is a symlink. Move it aside before installing the helper.')
    if app.exists():
        issue = helper_issue(app)
        if issue is None:
            print(app)
            return
        if issue == 'CALLBACK_APP_NOT_REGISTERED':
            try:
                register(app)
            except (OSError, subprocess.SubprocessError):
                sys.exit('Callback scheme registration failed. Check for another app claiming the scheme.')
            print(app)
            return
        try:
            with (app / 'Contents/Info.plist').open('rb') as stream:
                recognized = plistlib.load(stream).get('CFBundleIdentifier') == BUNDLE_ID
        except (OSError, AttributeError, ValueError, plistlib.InvalidFileException):
            recognized = False
        if not (args.repair and recognized):
            sys.exit(f'{app} already exists and is incompatible. Use --repair for the recognized Things helper.')
    try:
        with TemporaryDirectory(prefix='.things3e-build-', dir=applications) as folder:
            staging = Path(folder) / app.name
            executable = Path('Contents/MacOS') / EXECUTABLE
            binary = staging / executable
            binary.parent.mkdir(parents=True)
            shutil.copyfile(source / 'Info.plist', staging / 'Contents/Info.plist')
            subprocess.run(['/usr/bin/xcrun', 'swiftc', '-O', '-parse-as-library',
                            str(source / 'Callback.swift'), '-o', str(binary)], check=True)
            subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(staging)], check=True)
            previous = Path(folder) / 'previous'
            if app.exists():
                app.rename(previous)
            try:
                staging.rename(app)
                register(app)
            except BaseException:
                if app.exists():
                    app.rename(staging)
                if previous.exists():
                    previous.rename(app)
                raise
    except (OSError, subprocess.SubprocessError) as error:
        sys.exit(f'Callback app setup failed ({type(error).__name__}). Check the Swift tools or Launch Services registration.')
    print(app)


if __name__ == '__main__':
    main()
