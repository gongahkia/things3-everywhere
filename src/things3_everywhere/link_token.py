"""The Things link token, which Things asks for before a link may change an existing item.

The person types it at a hidden prompt and it goes to their login Keychain. It is never an
argument, an environment variable, a tool result or part of an error.
"""
import getpass
import re
import subprocess
import sys

from .errors import BridgeError

SERVICE, ACCOUNT = 'things3-everywhere', 'things-link-token'
TOKEN = re.compile(r'[A-Za-z0-9_-]{8,128}')
MISSING = 44  # errSecItemNotFound, as the security tool reports it
WHERE = 'Things > Settings > General > Enable Things URLs > Manage'


def _security(arguments, run, input=None):
    try:
        return run(['/usr/bin/security', *arguments], input=input, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        raise BridgeError('TOKEN_UNAVAILABLE', 'The Keychain could not be reached.') from None


def saved(run=subprocess.run):
    """Whether a token is stored, without reading it."""
    code = _security(['find-generic-password', '-s', SERVICE, '-a', ACCOUNT], run).returncode
    if code not in (0, MISSING):
        raise BridgeError('TOKEN_UNAVAILABLE', 'The Keychain could not be reached.')
    return code == 0


def read(run=subprocess.run):
    done = _security(['find-generic-password', '-s', SERVICE, '-a', ACCOUNT, '-w'], run)
    token = done.stdout.decode('utf-8', 'replace').strip() if done.returncode == 0 else ''
    if done.returncode == MISSING:
        raise BridgeError('TOKEN_MISSING', 'This change needs the Things link token. The person can add it by running '
                          '"things3-everywhere token set" in their own terminal.')
    if not TOKEN.fullmatch(token):
        raise BridgeError('TOKEN_UNAVAILABLE', 'The Things link token could not be read from the Keychain.')
    return token


def save(run=subprocess.run, ask=getpass.getpass, interactive=None):
    if not (sys.stdin.isatty() if interactive is None else interactive):
        raise BridgeError('INVALID_INPUT', 'Run this in your own terminal: the token is typed at a hidden prompt.')
    token = ask(f'Paste the token from {WHERE} (it stays hidden): ').strip()
    if not TOKEN.fullmatch(token):
        raise BridgeError('INVALID_INPUT', 'That does not look like a Things link token. Nothing was saved.')
    # on standard input, because other programs can see a command's arguments.
    command = f'add-generic-password -U -s {SERVICE} -a {ACCOUNT} -w {token}\n'
    done = _security(['-i'], run, command.encode())
    if done.returncode != 0 or read(run) != token:
        raise BridgeError('TOKEN_UNAVAILABLE', 'The Keychain did not save the token.')
    return {'token': 'saved'}


def remove(run=subprocess.run):
    code = _security(['delete-generic-password', '-s', SERVICE, '-a', ACCOUNT], run).returncode
    if code not in (0, MISSING):
        raise BridgeError('TOKEN_UNAVAILABLE', 'The Keychain did not remove the token.')
    return {'token': 'not_saved'}
