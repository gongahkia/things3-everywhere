"""Receive one windowless macOS URL callback through a private local socket."""

import os
from pathlib import Path
import socket
import subprocess

from .errors import BridgeError
from .url_creation import CallbackAddress


class AppCallbacks:
    def __init__(self, bundle, *, clock, ttl):
        self.bundle = Path(bundle)
        self.clock = clock
        self.deadline = clock() + ttl
        self.directory = self.socket = self.attempt = None
        self.bound_address = None

    def __enter__(self):
        executable = self.bundle / 'Contents/MacOS/things3e-callback'
        if not self.bundle.is_absolute() or self.bundle.suffix != '.app':
            raise BridgeError('CALLBACK_UNAVAILABLE', 'THINGS_CALLBACK_APP must be an absolute app bundle path.')
        try:
            result = subprocess.run([str(executable), '--check'], timeout=3,
                                    capture_output=True, check=False)
        except (OSError, subprocess.SubprocessError):
            result = None
        if result is None or result.returncode != 0 or result.stdout.strip() != b'ready':
            raise BridgeError('CALLBACK_UNAVAILABLE',
                              'The configured callback app is missing or is not registered for its URL scheme.')
        return self

    def address(self, nonce):
        address = CallbackAddress(None, nonce, via_app=True)
        if self.directory is not None:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'The callback socket is already reserved.')
        # Keep this path in sync with scripts/callback_app/Callback.swift.
        directory = Path(f'/tmp/things3e-{os.getuid()}-{nonce}')
        directory.mkdir(mode=0o700)
        self.directory = directory
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 16384)
        self.socket.bind(str(directory / 'ack'))
        self.bound_address = address
        return address

    def attach(self, attempt):
        if self.attempt is not None or attempt.prepared.callbacks != self.bound_address:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'Callback address does not match the reserved socket.')
        attempt.deadline = min(attempt.deadline, self.deadline)
        self.attempt = attempt

    def wait(self):
        if self.attempt is None:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'The active callback socket is not ready.')
        while self.attempt.result is None:
            self.socket.settimeout(max(0, self.attempt.deadline - self.clock()))
            try:
                payload = self.socket.recv(4097)
            except (TimeoutError, BlockingIOError):
                continue
            if len(payload) <= 4096:
                try:
                    target = payload.decode('ascii')
                except UnicodeError:
                    continue
                self.attempt.receive(target, self.bound_address.authority)
        return self.attempt.result

    def __exit__(self, *args):
        try:
            if self.socket is not None:
                self.socket.close()
            if self.directory is not None:
                (self.directory / 'ack').unlink(missing_ok=True)
                self.directory.rmdir()
        finally:
            if self.attempt is not None:
                self.attempt.close()
