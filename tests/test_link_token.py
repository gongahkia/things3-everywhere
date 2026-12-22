"""The link token goes to a synthetic Keychain here; the real one is never touched."""
from types import SimpleNamespace
import unittest

from things3_everywhere import link_token
from things3_everywhere.errors import BridgeError

SYNTHETIC = 'synthetic-token_123'


class Keychain:
    def __init__(self, broken=False):
        self.value, self.broken, self.argv = None, broken, []

    def __call__(self, argv, input=None, **_):
        self.argv += argv
        code, out = 0, b''
        if self.broken:
            code = 1
        elif argv[1] == '-i':
            self.value = input.decode().split()[-1]
        elif self.value is None:
            code = 44
        elif argv[1] == 'delete-generic-password':
            self.value = None
        elif argv[-1] == '-w':
            out = self.value.encode() + b'\n'
        return SimpleNamespace(returncode=code, stdout=out, stderr=b'')


class LinkTokenTests(unittest.TestCase):
    def code(self, call):
        with self.assertRaises(BridgeError) as caught:
            call()
        self.assertNotIn(SYNTHETIC, str(caught.exception.public()))
        return caught.exception.code

    def test_saved_read_and_removed_without_ever_being_an_argument(self):
        chain = Keychain()
        self.assertFalse(link_token.saved(chain))
        self.assertEqual(self.code(lambda: link_token.read(chain)), 'TOKEN_MISSING')
        result = link_token.save(chain, lambda prompt: f' {SYNTHETIC} ', True)
        self.assertEqual(result, {'token': 'saved'})
        self.assertEqual((link_token.saved(chain), link_token.read(chain)), (True, SYNTHETIC))
        self.assertFalse(any(SYNTHETIC in part for part in chain.argv))
        link_token.remove(chain)
        link_token.remove(chain)
        self.assertFalse(link_token.saved(chain))

    def test_only_a_person_at_a_terminal_can_save_and_only_a_plain_token(self):
        chain = Keychain()
        self.assertEqual(self.code(lambda: link_token.save(chain, lambda _: SYNTHETIC, False)), 'INVALID_INPUT')
        for bad in ('', 'short', 'two words here', 'line\nbreak-token', "quote'token-x"):
            self.assertEqual(self.code(lambda: link_token.save(chain, lambda _: bad, True)), 'INVALID_INPUT')
        self.assertIsNone(chain.value)

    def test_a_locked_keychain_is_not_called_a_missing_token(self):
        chain = Keychain(broken=True)
        for call in (link_token.read, link_token.saved, link_token.remove):
            self.assertEqual(self.code(lambda: call(chain)), 'TOKEN_UNAVAILABLE')


if __name__ == '__main__':
    unittest.main()
