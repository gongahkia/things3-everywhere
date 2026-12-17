import json
import os
import subprocess
import sys
import unittest


class BriefingCliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "things3_everywhere.cli", *args],
            capture_output=True, text=True, timeout=10,
            env={**os.environ, "THINGS_ALLOW_WRITES": "false"},
        )

    def test_fake_preview_runs_locally(self):
        result = self.run_cli("digest", "preview", "--fake")
        self.assertEqual(result.returncode, 0)
        body = json.loads(result.stdout)
        self.assertEqual(body["source"], "synthetic")
        self.assertEqual(body["outcome"], "local_preview")
        self.assertEqual(body["requests"], 0)
        self.assertEqual(result.stderr, "")

    def test_removed_send_and_preview_execute_are_rejected(self):
        for args in (("digest", "preview", "--execute"), ("digest", "send-once")):
            self.assertEqual(self.run_cli(*args).returncode, 2)

    def test_invalid_timezone_is_a_sanitized_error(self):
        result = self.run_cli("digest", "preview", "--fake", "--timezone", "INVALID_PRIVATE_SENTINEL")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "INVALID_TIMEZONE")
        self.assertNotIn("INVALID_PRIVATE_SENTINEL", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
