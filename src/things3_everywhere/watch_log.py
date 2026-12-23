"""What `watch` tells the person: a short log, an optional detailed one, and an optional file to share.

Titles are untrusted, so every line is made plain before colour is added. The file always has
the detail, but never task names or free text: it says how many such lines it left out.
"""

import fcntl
import os
import stat
from pathlib import Path
from time import localtime, strftime, time

from .errors import BridgeError

COLORS = {'ask': '1;36', 'wait': '1;33', 'good': '32', 'bad': '1;31', 'note': None, 'detail': '2'}
MAX_FILE_BYTES = 5_000_000


def plain(text):
    """One line; control characters cannot move the cursor, change colour or hide a line."""
    return ''.join(c if c.isprintable() else '?' for c in ' '.join(str(text).split()))


def overloaded(load=os.getloadavg, cores=os.cpu_count):
    """A sentence when far more is running than the Mac can do at once: then Things times out though nothing is broken."""
    now, count = load()[0], cores() or 1
    return f'This Mac is very busy (load {now:.0f} on {count} cores), so Things may not answer in time. Let other work finish' if now > 2 * count else None


def wants_color(stream, env=os.environ):
    return bool(getattr(stream, 'isatty', lambda: False)()) and not env.get('NO_COLOR') and env.get('TERM') != 'dumb'


def watching(path):
    """True while another process holds the folder, which is how `watch` claims it."""
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(descriptor)
    return False


def open_file(path, watched):
    """Append to a private file outside the folder the assistant can use."""
    path = Path(path).expanduser()
    path = path.parent.resolve() / path.name
    if path.is_relative_to(Path(watched).expanduser().resolve()):
        raise BridgeError('INVALID_INPUT', 'Keep the log outside the assistant\'s folder, so it cannot read or change it.')
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError:
        raise BridgeError('INVALID_INPUT', 'The log file could not be opened. Its folder must exist, and it cannot be a link.') from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        os.close(descriptor)
        raise BridgeError('INVALID_INPUT', 'The log must be your own ordinary file. Name a new one.')
    if info.st_size > MAX_FILE_BYTES:  # keep one older part and start again
        os.close(descriptor)
        os.replace(path, path.with_name(path.name + '.old'))
        return open_file(path, watched)
    os.fchmod(descriptor, 0o600)
    return os.fdopen(descriptor, 'a', encoding='utf-8')


class Log:
    def __init__(self, say=lambda line: None, *, verbose=False, color=False, file=None, clock=time):
        self.say, self.verbose, self.color, self.file, self.clock = say, verbose, color, file, clock

    def show(self, kind, text):
        """A line for the Terminal only, made plain first."""
        self._show(kind, text if text.isprintable() else plain(text))

    def _show(self, kind, text):
        code = COLORS[kind] if self.color else None
        self.say(f'\x1b[{code}m{text}\x1b[0m' if code else text)

    def _record(self, text):
        if self.file is not None:
            try:
                self.file.write(text + '\n')
                self.file.flush()
            except OSError:
                self.file = None  # a full disk must not stop a change halfway.
                self._show('bad', 'The log file can no longer be written; the log goes on here only.')

    def line(self, kind, text, *names, shared=None):
        """`names` are lines holding task names. `shared` replaces a text that may hold some in the file."""
        now = localtime(self.clock())
        self._show(kind, strftime('%H:%M:%S', now) + '  ' + plain(text))
        for name in names:
            self._show('note', ' ' * (10 + len(name) - len(name.lstrip(' '))) + plain(name))
        self._record(strftime('%Y-%m-%d %H:%M:%S', now) + '  ' + plain(text if shared is None else shared)
                     + (f' [{len(names)} line(s) with task names left out]' if names else ''))

    def detail(self, text, shared=None):
        if self.verbose:
            self._show('detail', ' ' * 10 + plain(text))
        self._record(' ' * 21 + plain(text if shared is None else shared))
