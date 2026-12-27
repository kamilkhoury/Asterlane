"""Protocol fixtures. No network or system trust changes."""

import hashlib
import io
import os
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

from asterlane import download

URL = "https://example.invalid/file"
BODY = b"abcdef"
EXPECTED = hashlib.sha256(BODY).hexdigest()


class Reply(io.BytesIO):
    def __init__(self, body=BODY, code=200, etag='"first"', span=None):
        super().__init__(body)
        self.status = code
        self.headers = Message()
        self.headers["Content-Length"] = str(len(BODY) if code == 200 else len(body))
        if etag:
            self.headers["ETag"] = etag
        if span:
            self.headers["Content-Range"] = span


@unittest.skipUnless(os.name == "posix", "Private staging requires POSIX")
class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "out"
        self.state = Path(temp.name) / "state"
        self.client = Mock()
        mocks = patch.multiple(
            download, HTTPSConnection=Mock(return_value=self.client), time=Mock(monotonic=lambda: 1)
        )
        mocks.start()
        self.addCleanup(mocks.stop)

    def fetch(self, *responses):
        self.client.getresponse.side_effect = responses
        download.fetch(URL, self.file, EXPECTED, self.state)

    def test_retry_resume(self):
        self.fetch(Reply(b"abc"), Reply(b"def", 206, span="bytes 3-5/6"))
        self.assertEqual(self.file.read_bytes(), BODY)
        headers = self.client.request.call_args.kwargs["headers"]
        self.assertEqual(headers["If-Range"], '"first"')
        self.assertEqual(headers["Range"], "bytes=3-")
        self.assertEqual(download.status(self.state)["sha256"], EXPECTED)
        with self.assertRaises(ValueError):
            self.fetch(Reply())

    def test_reopen_and_reject_changed_metadata(self):
        with self.assertRaises(ValueError):
            self.fetch(Reply(b"abc"), Reply())
        for response in (
            Reply(b"def", 206, etag='"next"', span="bytes 3-5/6"),
            Reply(b"def", 206, span="bytes 2-5/6"),
            Reply(b"def", 206, span="bytes 3-5/7"),
        ):
            with self.assertRaises(ValueError):
                self.fetch(response)
            self.assertFalse(self.file.exists())
        self.fetch(Reply(b"def", 206, span="bytes 3-5/6"))
        self.assertEqual(self.file.read_bytes(), BODY)

    def test_digest_and_redirect(self):
        with self.assertRaises(ValueError):
            self.fetch(Reply(code=302))
        with self.assertRaises(ValueError):
            self.fetch(Reply(b"xxxxxx"))
        self.assertFalse(self.file.exists())

    def test_weak_etag(self):
        with self.assertRaises(ValueError):
            self.fetch(Reply(b"abc", etag='W/"first"'))
        self.assertEqual(self.client.request.call_count, 1)

    def test_invalid_url_and_digest(self):
        for url in (
            "http://example.invalid",
            URL + "?x=1",
            URL + "#test",
            "https://user@example.invalid",
        ):
            with self.assertRaises(ValueError):
                download.fetch(url, self.file, EXPECTED)
        with self.assertRaises(ValueError):
            download.fetch(URL, self.file, "")
        self.client.request.assert_not_called()

    def test_retry_bound(self):
        with self.assertRaises(ConnectionError):
            self.fetch(*[Reply(code=503) for _ in range(3)])
        self.assertEqual(self.client.request.call_count, 3)
        self.assertFalse(self.file.exists())

    def test_retained_mismatch(self):
        with self.assertRaises(ValueError):
            self.fetch(Reply(b"abc"), Reply())
        part = next((self.file.parent / download.STAGING).glob("*.part"))
        part.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.fetch(Reply())
        self.assertEqual(part.read_bytes(), b"bad")
        self.assertFalse(self.file.exists())

    def test_restart_ticket_and_crash_tail(self):
        self.client.getresponse.side_effect = [Reply(b"abc"), Reply()]
        with patch.object(download.time, "time", return_value=100), self.assertRaises(ValueError):
            download.fetch(URL, self.file, EXPECTED, self.state, remember=True)
        part = next((self.file.parent / download.STAGING).glob("*.part"))
        part.write_bytes(b"abcde")
        self.client.getresponse.side_effect = [Reply(b"def", 206, span="bytes 3-5/6")]
        with patch.object(download.time, "time", return_value=101):
            self.assertEqual(download.fetch(None, None, None, self.state, recover=True), EXPECTED)
        self.assertFalse((self.state / "restart.json").exists())
        self.assertEqual(self.file.read_bytes(), BODY)

    def test_corrupt_crash_tail_retained(self):
        with self.assertRaises(ValueError):
            self.fetch(Reply(b"abc"), Reply())
        part = next((self.file.parent / download.STAGING).glob("*.part"))
        part.write_bytes(b"abcxx")
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.fetch(Reply(b"def", 206, span="bytes 3-5/6"))
        self.assertEqual(part.read_bytes(), b"abcxx")
        self.assertFalse(self.file.exists())

    def test_expired_restart_ticket(self):
        self.client.getresponse.side_effect = [Reply(code=302)]
        with patch.object(download.time, "time", return_value=100), self.assertRaises(ValueError):
            download.fetch(URL, self.file, EXPECTED, self.state, remember=True)
        with (
            patch.object(download.time, "time", return_value=900000),
            self.assertRaises(ValueError),
        ):
            download.fetch(None, None, None, self.state, recover=True)
        self.assertEqual(self.client.request.call_count, 1)
