from datetime import datetime, timezone, tzinfo
import os
import unittest
from unittest.mock import patch

from things3_everywhere.briefing import briefing, read_only_service
from things3_everywhere.digest import format_digest, local_day
from things3_everywhere.errors import BridgeError


class DigestSafetyTests(unittest.TestCase):
    now = datetime(2030, 4, 4, 16, tzinfo=timezone.utc)

    def test_read_only_composition_ignores_global_write_opt_in(self):
        with patch.dict(os.environ, {"THINGS_ALLOW_WRITES": "true"}):
            service = read_only_service()
        self.assertFalse(service.policy.enabled)
        self.assertFalse(service.adapter.policy.enabled)
        self.assertFalse(service.adapter.transport.policy.enabled)

    def test_bad_options_fail_before_live_reads(self):
        for options in ({"zone": ""}, {"zone": "Invalid/PrivateZone"}, {"now": "invalid"},
                        {"fake": 1}):
            with self.subTest(options=options), self.assertRaises(BridgeError):
                briefing(service_factory=lambda: self.fail("Unexpected live read"), **options)

    def test_malformed_structured_data_is_explicit(self):
        for page in ({"tasks": None}, {"tasks": [None]}, {"tasks": [{"id": "a"}]},
                     {"tasks": [], "has_more": "true"},
                     {"tasks": [{"id": "a", "title": "\ud800"}]}):
            with self.subTest(page=page), self.assertRaises(BridgeError) as caught:
                format_digest(page, now=self.now)
            self.assertEqual(caught.exception.code, "INVALID_INPUT")

    def test_determinism_and_no_dependency_on_host_timezone(self):
        page = {"tasks": [{"id": "synthetic-a", "title": "Read 雪", "notes": "PRIVATE_NOTES",
                           "tags": ["PRIVATE_TAG"], "deadline": None}], "has_more": False}
        with patch.dict(os.environ, {"TZ": "America/Los_Angeles"}):
            first = format_digest(page, now=self.now)
        with patch.dict(os.environ, {"TZ": "UTC"}):
            second = format_digest(page, now=self.now)
        self.assertEqual(first, second)
        self.assertIn("2030-04-05", first)
        self.assertNotIn("PRIVATE_", first)
        self.assertNotIn("synthetic-a", first)

    def test_timezone_with_no_offset_is_not_assumed_to_be_local(self):
        class NoOffset(tzinfo):
            def utcoffset(self, dt):
                return None
        with self.assertRaises(BridgeError):
            local_day(self.now.replace(tzinfo=NoOffset()))

    def test_long_title_is_preserved(self):
        title = "Synthetic 🐢 e\u0301 雪 " * 1000
        digest = format_digest({"tasks": [{"id": "a", "title": title}]}, now=self.now)
        self.assertIn(title, digest)

if __name__ == "__main__":
    unittest.main()
