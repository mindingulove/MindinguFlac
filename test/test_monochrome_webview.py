import os
import sys
import unittest
from urllib.parse import parse_qs, urlsplit
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import backend_monochrome
import monochrome_webview as mono


class HiddenWebViewTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)
        mono._cached = {}
        mono._failed_until = 0
        self.addCleanup(setattr, mono, "_cached", {})
        self.addCleanup(setattr, mono, "_failed_until", 0)

    def test_session_reused_until_expiration(self):
        value = {"session": "test-secret", "expires": 2000, "user_agent": "Native WebView"}
        with patch.object(mono.time, "time", return_value=1000) as clock, \
                patch.object(mono, "_desktop_session", return_value=value) as verify:
            self.assertEqual(mono.playback_session(), value)
            self.assertEqual(mono.playback_session(), value)
            verify.assert_called_once()
            clock.return_value = 1950
            self.assertEqual(mono.current_session(), {})
            verify.return_value = {**value, "expires": 3000}
            self.assertEqual(mono.playback_session()["expires"], 3000)
            self.assertEqual(verify.call_count, 2)

    def test_failure_cools_down_and_does_not_expose_upstream_secrets(self):
        with patch.object(mono.time, "time", return_value=1000), \
                patch.object(mono, "_desktop_session", side_effect=RuntimeError("secret-token")) as verify:
            for _ in range(2):
                with self.assertRaises(RuntimeError) as raised:
                    mono.playback_session()
                self.assertNotIn("secret-token", str(raised.exception))
            verify.assert_called_once()

    def test_android_uses_app_webview_bridge(self):
        bridge = SimpleNamespace(requestSession=Mock(return_value='{"session":"test","expires":2000,"user_agent":"Android WebView"}'))
        jclass = Mock(return_value=bridge)
        with patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "1"}), \
                patch.dict(sys.modules, {"java": SimpleNamespace(jclass=jclass)}), \
                patch.object(mono.time, "time", return_value=1000):
            self.assertEqual(mono.playback_session()["session"], "test")
        jclass.assert_called_once_with("com.mindinguflac.android.MonochromeVerification")
        self.assertIn("turnstile.render", bridge.requestSession.call_args.args[0])
        self.assertEqual(bridge.requestSession.call_args.args[1], 120000)

    def test_android_cancellation_can_be_retried_without_cooldown(self):
        bridge = SimpleNamespace(requestSession=Mock(side_effect=[
            '{"error":"cancelled"}',
            '{"session":"test","expires":2000,"user_agent":"Android WebView"}',
        ]))
        with patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "1"}), \
                patch.dict(sys.modules, {"java": SimpleNamespace(jclass=lambda name: bridge)}), \
                patch.object(mono.time, "time", return_value=1000):
            with self.assertRaisesRegex(mono.VerificationFailed, "cancelled") as raised:
                mono.playback_session()
            self.assertEqual(raised.exception.http_status, 0)
            self.assertEqual(mono.playback_session()["session"], "test")

    def test_android_reports_controlled_timeout_without_upstream_secrets(self):
        for code, expected in (("timeout", "timed out"), ("unavailable", "Open Mindinguflac"),
                               ("secret-token", "verification failed")):
            bridge = SimpleNamespace(requestSession=Mock(return_value='{"error":"' + code + '"}'))
            mono._failed_until = 0
            with self.subTest(code=code), patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "1"}), \
                    patch.dict(sys.modules, {"java": SimpleNamespace(jclass=lambda name: bridge)}), \
                    patch.object(mono.time, "time", return_value=1000):
                with self.assertRaisesRegex(mono.VerificationFailed, expected) as raised:
                    mono.playback_session()
                self.assertNotIn("secret-token", str(raised.exception))
                self.assertEqual(raised.exception.http_status, 0)

    def test_desktop_webview_is_hidden_without_python_bridge_and_destroyed(self):
        window = SimpleNamespace(get_current_url=lambda: "https://monochrome.st/",
                                 evaluate_js=Mock(side_effect=[True, {"state": "ready", "session": "test"}]),
                                 destroy=Mock())
        webview = SimpleNamespace(create_window=Mock(return_value=window),
                                  errors=SimpleNamespace(JavascriptException=type("JSException", (Exception,), {})))
        with patch.object(mono, "_desktop_window", object()), patch.object(mono.sys, "platform", "darwin"), \
                patch.dict(sys.modules, {"webview": webview}):
            self.assertEqual(mono._desktop_session(1)["session"], "test")
        self.assertTrue(webview.create_window.call_args.kwargs["hidden"])
        self.assertIsNone(webview.create_window.call_args.kwargs["js_api"])
        window.destroy.assert_called_once()

    def test_untrusted_navigation_is_never_injected_and_view_is_cleaned_up(self):
        window = SimpleNamespace(get_current_url=lambda: "https://monochrome.st.evil/",
                                 evaluate_js=Mock(), destroy=Mock())
        webview = SimpleNamespace(create_window=Mock(return_value=window))
        with patch.object(mono, "_desktop_window", object()), patch.object(mono.sys, "platform", "darwin"), \
                patch.dict(sys.modules, {"webview": webview}), \
                patch.object(mono.time, "monotonic", side_effect=[0, 0, 2]), patch.object(mono.time, "sleep"):
            with self.assertRaises(TimeoutError):
                mono._desktop_session(1)
        window.evaluate_js.assert_not_called()
        window.destroy.assert_called_once()


class StreamDescriptorTests(unittest.TestCase):
    def setUp(self):
        self.current = patch.object(mono, "current_session", return_value={})
        self.current_session = self.current.start()
        self.addCleanup(self.current.stop)
        self.verify = patch.object(mono, "playback_session", return_value={
            "session": "issued-secret", "expires": 2000, "user_agent": "Native WebView",
        })
        self.solver = self.verify.start()
        self.addCleanup(self.verify.stop)

    def response(self, status=200, payload=None):
        return SimpleNamespace(status_code=status, json=lambda: payload, close=Mock())

    def test_descriptor_uses_issued_session_and_preserves_native_user_agent(self):
        rejected = self.response(401)
        accepted = self.response(payload={"url": "https://api.jukebox.work/v2/media/test", "lossless": True})
        client = SimpleNamespace(get=Mock(side_effect=[rejected, accepted]), headers={})
        url = "https://api.jukebox.work/v2/play/newapi%3A123"
        self.assertEqual(backend_monochrome.resolve_stream_request(url, client), "https://api.jukebox.work/v2/media/test")
        self.solver.assert_called_once()
        self.assertEqual(client.get.call_count, 2)
        self.assertEqual(client.get.call_args.kwargs["params"]["s"], "issued-secret")
        self.assertEqual(client.headers["User-Agent"], "Native WebView")
        self.assertNotIn("issued-secret", url)
        rejected.close.assert_called_once()
        accepted.close.assert_called_once()

    def test_rate_limit_does_not_launch_verification(self):
        client = SimpleNamespace(get=Mock(return_value=self.response(429)), headers={})
        with self.assertRaises(backend_monochrome.StreamUnavailable) as raised:
            backend_monochrome.resolve_stream_request("https://api.jukebox.work/v2/play/123", client)
        self.assertEqual(raised.exception.status, 429)
        self.solver.assert_not_called()

    def test_external_media_uses_official_proxy_with_session(self):
        media = "https://media.example.net/audio.flac?signature=fixture%2Bvalue"
        self.current_session.return_value = {"session": "cached-session", "user_agent": "Native WebView"}
        client = SimpleNamespace(get=Mock(return_value=self.response(payload={"url": media, "lossless": True})), headers={})
        resolved = urlsplit(backend_monochrome.resolve_stream_request(
            "https://api.jukebox.work/v2/play/123", client))
        self.assertEqual((resolved.scheme, resolved.netloc, resolved.path),
                         ("https", "api.jukebox.work", "/v2/media"))
        self.assertEqual(parse_qs(resolved.query), {"u": [media], "s": ["cached-session"]})
        self.solver.assert_not_called()

    def test_current_provider_ids_remain_playable(self):
        for provider in ("newapi", "fallback", "fallback2", "default", "pooh", "senl", "x"):
            url = f"https://api.jukebox.work/v2/play/{provider}%3Afixture_123"
            with self.subTest(provider=provider):
                self.assertEqual(backend_monochrome.canonical_stream_url(url), url)

    def test_descriptor_and_media_transfer_start_one_shared_buffer(self):
        import native_audio

        body = b"fLaC" + b"fixture bytes" * 100
        media_url = "https://media.example.net/audio.flac?signature=fixture"
        descriptor = self.response(payload={"url": media_url, "lossless": True})
        media = MagicMock(status_code=206, headers={"Content-Range": f"bytes 0-{len(body)-1}/{len(body)}"})
        media.__enter__.return_value = media
        media.iter_bytes.return_value = iter([body])
        client = SimpleNamespace(get=Mock(return_value=descriptor), headers={},
                                 stream=Mock(return_value=media), close=Mock())
        self.current_session.return_value = {"session": "cached-session", "user_agent": "Native WebView"}
        with patch.object(native_audio._MonochromeFetch, "_session", return_value=client), \
                patch.object(native_audio, "_on_android", return_value=False):
            fetch = native_audio._MonochromeFetch("https://api.jukebox.work/v2/play/123987")
            self.addCleanup(fetch.cancel)
            fetch.thread.join(timeout=2)
        self.assertFalse(fetch.thread.is_alive())
        self.assertTrue(fetch.done, fetch.error)
        self.assertEqual(fetch.path.read_bytes(), body)
        self.assertEqual(fetch.total, len(body))
        client.get.assert_called_once()
        client.stream.assert_called_once()
        self.assertEqual(parse_qs(urlsplit(client.stream.call_args.args[1]).query),
                         {"u": [media_url], "s": ["cached-session"]})
        self.assertEqual(client.stream.call_args.kwargs["headers"]["Range"], "bytes=0-")
        self.assertEqual(client.headers["User-Agent"], "Native WebView")
        client.close.assert_called_once()

    def test_repeated_denial_stops_after_one_verification(self):
        client = SimpleNamespace(get=Mock(side_effect=[self.response(403), self.response(403)]), headers={})
        with self.assertRaises(backend_monochrome.StreamUnavailable):
            backend_monochrome.resolve_stream_request("https://api.jukebox.work/v2/play/123", client)
        self.assertEqual(client.get.call_count, 2)
        self.solver.assert_called_once()

    def test_cancelled_verification_is_not_an_upstream_rejection(self):
        self.solver.side_effect = mono.VerificationFailed("cancelled")
        client = SimpleNamespace(get=Mock(return_value=self.response(401)), headers={})
        with self.assertRaisesRegex(backend_monochrome.StreamUnavailable, "cancelled") as raised:
            backend_monochrome.resolve_stream_request("https://api.jukebox.work/v2/play/123", client)
        self.assertEqual(raised.exception.status, 0)

    def test_untrusted_media_host_and_lossy_audio_rejected(self):
        for payload in ({"url": "https://127.0.0.1/private"},
                        {"url": "https://[::1]/private"},
                        {"url": "https://localhost/private"},
                        {"url": "http://media.example.net/audio.flac"},
                        {"url": "https://name:password@media.example.net/audio.flac"},
                        {"url": "https://api.jukebox.work/v2/media/test", "lossless": False}):
            with self.subTest(payload=payload):
                client = SimpleNamespace(get=Mock(return_value=self.response(payload=payload)), headers={})
                with self.assertRaises(backend_monochrome.StreamUnavailable):
                    backend_monochrome.resolve_stream_request("https://api.jukebox.work/v2/play/123", client)
