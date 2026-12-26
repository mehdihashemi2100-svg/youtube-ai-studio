from __future__ import annotations

import http.server
import json
import queue
import sys
import uuid
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (sets sys.path)
import app
import requests


class SecretRedactionTests(unittest.TestCase):
    def setUp(self):
        app._SECRET_VALUES.clear()

    def test_api_keys_round_trip_through_os_keyring_backend(self):
        storage = {}
        fake_keyring = mock.Mock()
        fake_keyring.set_password.side_effect = (
            lambda service, name, value: storage.__setitem__((service, name), value)
        )
        fake_keyring.get_password.side_effect = (
            lambda service, name: storage.get((service, name))
        )
        fake_keyring.delete_password.side_effect = (
            lambda service, name: storage.pop((service, name), None)
        )
        values = {
            "pixabay": "PIXABAY-SECRET-123",
            "dvids": "DVIDS-SECRET-456",
            "pexels": "",
            "youtube": "YOUTUBE-SECRET-789",
        }
        with mock.patch.dict("sys.modules", {"keyring": fake_keyring}):
            saved, note = app.save_api_keys_securely(values)
            loaded = app.load_saved_api_keys()
        self.assertTrue(saved, note)
        self.assertIn("Credential Manager", note)
        self.assertEqual(loaded, values)
        self.assertNotIn(("pexels"), [name for _service, name in storage])

    @unittest.skipUnless(sys.platform == "win32", "Windows Credential Manager integration runs on Windows CI")
    def test_real_windows_credential_manager_round_trip(self):
        import keyring
        try:
            from keyring.backends.Windows import WinVaultKeyring
        except Exception as exc:
            self.skipTest(f"Windows Credential Manager backend is unavailable: {exc}")
        backend = keyring.get_keyring()
        if not isinstance(backend, WinVaultKeyring):
            self.skipTest(f"Active keyring backend is not WinVaultKeyring: {type(backend).__name__}")

        service = f"MehdiSmartStudio.CI.{uuid.uuid4()}"
        account = "temporary-credential-manager-probe"
        secret = f"temporary-{uuid.uuid4()}-never-a-real-provider-key"
        try:
            with mock.patch.object(app, "KEYRING_SERVICE", service), \\
                 mock.patch.object(app, "API_KEY_NAMES", (account,)):
                saved, note = app.save_api_keys_securely({account: secret})
                self.assertTrue(saved, note)
                self.assertEqual(app.load_saved_api_keys(), {account: secret})
            # Read the record straight back from Windows Credential Manager,
            # outside the app wrapper, to verify the OS backend actually stored it.
            self.assertEqual(backend.get_password(service, account), secret)
        finally:
            try:
                backend.delete_password(service, account)
            except Exception:
                pass

    def test_keyring_failure_is_reported_without_claiming_keys_were_saved(self):
        secret = "CREDENTIAL-SECRET-987"
        app.register_secrets(secret)
        fake_keyring = mock.Mock()
        fake_keyring.set_password.side_effect = RuntimeError(f"failure for {secret}")
        with mock.patch.dict("sys.modules", {"keyring": fake_keyring}):
            saved, note = app.save_api_keys_securely({"pixabay": secret})
        self.assertFalse(saved)
        self.assertNotIn(secret, note)
        self.assertIn("were not saved", note)

    def test_requests_style_error_messages_lose_the_key(self):
        app.register_secrets("PIXABAYSECRET123")
        msg = "429 Client Error: Too Many Requests for url: https://pixabay.com/api/videos/?key=PIXABAYSECRET123&q=ai"
        self.assertNotIn("PIXABAYSECRET123", app.redact(msg))

    def test_unregistered_key_parameters_are_still_masked(self):
        for url in ("https://x/y?api_key=abcDEF123456&z=1", "https://x/y?foo=1&key=abcDEF123456", "https://x/y?access_token=abcDEF123456"):
            self.assertNotIn("abcDEF123456", app.redact(url))

    def test_cache_key_is_not_mangled(self):
        self.assertEqual(app.redact("cache_key=hello"), "cache_key=hello")

    def test_log_queue_is_redacted(self):
        app.register_secrets("DVIDSSECRET999")
        q: queue.Queue = queue.Queue()
        app.logq(q, "failed: https://api.dvidshub.net/search?api_key=DVIDSSECRET999")
        self.assertNotIn("DVIDSSECRET999", q.get()[1])

    def test_provider_errors_never_reach_the_ui_with_a_key(self):
        app.register_secrets("LEAKYKEY000111")
        def boom(*a, **k):
            raise requests.HTTPError("403 for url: https://pixabay.com/api/videos/?key=LEAKYKEY000111&q=x")
        scenes = [{"heading": "h", "narration": "n", "visual_queries": ["q"]}]
        q: queue.Queue = queue.Queue()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(app, "pixabay_search", boom), \
                mock.patch.object(app, "commons_search", return_value=[]), \
                mock.patch.object(app, "nasa_video_search", return_value=[]), \
                mock.patch.object(app, "loc_video_search", return_value=[]), \
                mock.patch.object(app, "internet_archive_video_search", return_value=[]), \
                mock.patch.object(app, "ollama_has_model", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                app.discover_footage(scenes, "", "LEAKYKEY000111", "", "", "m", False, Path(tmp), q)
        text = app.redact(str(ctx.exception))
        self.assertNotIn("LEAKYKEY000111", text)
        while not q.empty():
            self.assertNotIn("LEAKYKEY000111", q.get()[1])


class ProviderParsingTests(unittest.TestCase):
    def test_pixabay_query_is_limited_to_100_chars_and_cached(self):
        payload = {"hits": [{"id": 7, "pageURL": "https://pixabay.com/videos/x-7/", "user": "Jane", "duration": 12,
                              "videos": {"large": {"url": "https://cdn/x_large.mp4", "width": 1920},
                                         "medium": {"url": "https://cdn/x_med.mp4", "width": 1280},
                                         "tiny": {"url": "https://cdn/x_tiny.mp4", "width": 480}}}]}
        fake = mock.Mock()
        fake.json.return_value = payload
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(app, "USER_DATA_DIR", Path(tmp)), \
                mock.patch.object(app, "_pixabay_get", return_value=fake) as get:
            res = app.pixabay_search("a" * 300, "KEY123456", 6)
            self.assertEqual(len(get.call_args[0][0]["q"]), 100)
            res2 = app.pixabay_search("a" * 300, "KEY123456", 6)
            self.assertEqual(get.call_count, 1, "second call must come from the 24 h cache")
        self.assertEqual(res[0]["url"], "https://cdn/x_med.mp4")     # 1280 px preferred over 1920
        self.assertEqual(res[0]["license_status"], "ALLOWLISTED_PIXABAY_CONTENT_LICENSE")
        self.assertEqual(res, res2)

    def test_pixabay_retries_once_after_429(self):
        r429, r200 = mock.Mock(status_code=429, headers={"X-RateLimit-Reset": "2"}), mock.Mock(status_code=200)
        r200.raise_for_status.return_value = None
        with mock.patch.object(app.requests, "get", side_effect=[r429, r200]) as get, mock.patch.object(app.time, "sleep") as sleep:
            out = app._pixabay_get({"key": "k", "q": "x"})
        self.assertIs(out, r200)
        self.assertEqual(get.call_count, 2)
        self.assertTrue(sleep.called)

    def test_commons_license_policy(self):
        def ext(short, url, artist="Jane Doe", **more):
            d = {"LicenseShortName": {"value": short}, "LicenseUrl": {"value": url}, "Artist": {"value": artist}}
            d.update(more)
            return d
        by = "https://creativecommons.org/licenses/by/4.0"
        self.assertTrue(app.commons_license_decision(ext("CC BY 4.0", by))[0])
        self.assertTrue(app.commons_license_decision(ext("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"))[0])
        self.assertTrue(app.commons_license_decision(ext("Public domain", ""))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0"))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0"))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0"))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY 4.0", by, artist="Unknown"))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY 4.0", ""))[0])
        self.assertFalse(app.commons_license_decision(ext("Custom licence", "https://example.com/l"))[0])
        self.assertFalse(app.commons_license_decision(ext("CC BY 4.0", by, NonFree={"value": "true"}))[0])

    def test_dvids_url_extraction_prefers_mp4_and_skips_thumbnails(self):
        asset = {"results": {"files": [{"url": "https://x/thumb/a.jpg"}, {"download_url": "https://x/a_720.mp4"},
                                       {"src": "https://x/a_1080.mp4"}], "page": {"url": "https://www.dvidshub.net/video/1"}}}
        urls = app.dvids_extract_video_urls(asset)
        self.assertTrue(urls[0].endswith(".mp4"))
        self.assertFalse(any(u.endswith(".jpg") for u in urls))
        self.assertNotIn("https://www.dvidshub.net/video/1", urls)

    def test_to_int_handles_text_durations(self):
        self.assertEqual(app._to_int("00:01:32"), 92)
        self.assertEqual(app._to_int("12"), 12)
        self.assertEqual(app._to_int(None), 0)
        self.assertEqual(app._to_int("n/a"), 0)


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):  # silence
        pass

    def do_GET(self):
        if self.path == "/video.mp4":
            body, ctype = b"\x00" * 200_000, "video/mp4"
        elif self.path == "/page.html":
            body, ctype = b"<html>not a video</html>", "text/html"
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class DownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_good_download_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "a.mp4"
            app.download_file(f"http://127.0.0.1:{self.port}/video.mp4", dest)
            self.assertEqual(dest.stat().st_size, 200_000)
            self.assertFalse(list(Path(tmp).glob("*.part")))

    def test_html_response_is_rejected_and_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "a.mp4"
            with self.assertRaises(RuntimeError):
                app.download_file(f"http://127.0.0.1:{self.port}/page.html", dest)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_size_limit_and_scheme_limit(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(app, "MAX_DOWNLOAD_BYTES", 1000):
            with self.assertRaises(RuntimeError):
                app.download_file(f"http://127.0.0.1:{self.port}/video.mp4", Path(tmp) / "a.mp4")
            self.assertEqual(list(Path(tmp).iterdir()), [])
        with self.assertRaises(RuntimeError):
            app.download_file("file:///etc/passwd", Path("x.mp4"))

    def test_cancel_stops_download(self):
        ev = threading.Event(); ev.set()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(app.CancelledError):
                app.download_file(f"http://127.0.0.1:{self.port}/video.mp4", Path(tmp) / "a.mp4", ev)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
