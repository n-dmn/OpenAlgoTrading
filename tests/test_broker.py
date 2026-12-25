import json
import unittest
from unittest import mock

from broker.kite import KiteError, checksum, get, request_token
from scanner.update import fetch_rows


class Reply:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps({"data": {"ok": 1}}).encode()


class BrokerTest(unittest.TestCase):
    def test_reads_use_get_with_the_session(self):
        with mock.patch("urllib.request.urlopen", return_value=Reply()) as sent:
            get("/user/profile", {"KITE_API_KEY": "k", "KITE_ACCESS_TOKEN": "t"})
        req = sent.call_args[0][0]
        self.assertEqual((req.get_method(), req.get_header("Authorization")), ("GET", "token k:t"))

    def test_token_from_redirect_address(self):
        self.assertEqual(request_token("http://127.0.0.1/?status=success&request_token=abc"), "abc")
        self.assertEqual(request_token(" abc "), "abc")
        self.assertEqual(len(checksum("a", "b", "c")), 64)

    def test_lost_session_stops_the_fetch(self):
        def signed_out(*a):
            raise KiteError("expired", True)

        with self.assertRaises(KiteError):
            fetch_rows({"from_date": "2026-12-17", "symbols": {"A": 1}}, "2026-12-24", signed_out, 0)


if __name__ == "__main__":
    unittest.main()
