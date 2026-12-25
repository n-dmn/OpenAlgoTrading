import pathlib
import tempfile
import unittest
import urllib.error
from unittest import mock

from notify.__main__ import call, chunks, private_chats, read_env, write_env


class NotifyTest(unittest.TestCase):
    def test_env_keeps_other_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / ".env"
            path.write_text("\ufeffOTHER=1\nTELEGRAM_CHAT_ID=old\n", encoding="utf-8")
            write_env({"TELEGRAM_CHAT_ID": 42}, path)
            self.assertEqual(read_env(path), {"OTHER": "1", "TELEGRAM_CHAT_ID": "42"})

    def test_long_text_is_split(self):
        parts = chunks("line\n" * 100, limit=40)
        self.assertTrue(all(len(p) <= 40 for p in parts))
        self.assertEqual("".join(parts).count("line"), 100)

    def test_only_private_chats(self):
        updates = [{"message": {"chat": {"id": 1, "type": "private", "first_name": "A"}}},
                   {"message": {"chat": {"id": 2, "type": "group"}}}]
        self.assertEqual(private_chats(updates), {1: "A"})

    def test_errors_hide_the_token(self):
        failure = urllib.error.URLError("no network")
        with mock.patch("urllib.request.urlopen", side_effect=failure):
            with self.assertRaises(SystemExit) as caught:
                call("SECRET", "getMe")
        self.assertNotIn("SECRET", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
