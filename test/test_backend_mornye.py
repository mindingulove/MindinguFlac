"""backend_mornye stops at once while the provider gateway answers 429."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import backend_mornye  # noqa: E402
from mornye.core import signed_session_mobile  # noqa: E402


class _Manager:
    def __init__(self):
        self._lock = threading.Lock()
        self._cancel_flags = set()
        self.messages = []

    def _append_cache_event(self, job, kind, message):
        self.messages.append(message)


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.job = {"id": "local", "mode": "stream"}
        self.manager = _Manager()
        self.addCleanup(backend_mornye.verification_pending.clear)

    def watch(self, seconds, statuses):
        with patch.object(backend_mornye, "_raise_if_rate_limited"), \
             patch.object(backend_mornye.time, "sleep"), \
             patch.object(backend_mornye.time, "monotonic", side_effect=seconds), \
             patch.object(backend_mornye, "request", side_effect=statuses) as req:
            self.req = req
            backend_mornye._watch_download("remote", self.job, self.manager)

    def test_queue_stall_cancels_and_allows_stream_fallback(self):
        with self.assertRaisesRegex(RuntimeError, "stalled"):
            self.watch([0, 1, 16], [{"status": "queued"}, {"status": "queued"}, {}])
        self.assertEqual(self.req.call_args.args, ("POST", "/downloads/remote/cancel"))
        self.assertIn("queue", self.manager.messages[0])

    def test_no_audio_stall_even_when_local_api_stops_responding(self):
        with self.assertRaisesRegex(RuntimeError, "stalled"):
            self.watch([0, 1, 46], [{"status": "running"}, backend_mornye.Timeout(), {}])
        self.assertEqual(self.req.call_args.args[0], "POST")

    def test_verification_does_not_exhaust_audio_wait(self):
        def poll(*args, **kwargs):
            n = self.req.call_count
            if n == 1:
                backend_mornye.verification_pending.set()
            if n == 3:
                backend_mornye.verification_pending.clear()
            return {"status": "done" if n == 5 else "running"}
        self.watch([0, 1, 120, 121, 155], poll)
        self.assertIn("verification", self.manager.messages[0])
        self.assertIn("provider audio", self.manager.messages[2])

    def test_bytes_extend_download_and_done_exits(self):
        def poll(*args, **kwargs):
            self.job["_last_active_bytes"] = self.req.call_count * 1024
            return {"status": "DONE" if self.req.call_count == 4 else "RUNNING"}
        self.watch([0, 1, 51, 335], poll)
        self.assertIn("Downloading audio", self.manager.messages[0])
        self.assertIn("completed", self.manager.messages[-1])


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        # Exercise the bundled extension, independent of any local installation.
        env = patch.dict(os.environ, MORNYE_EXT_DIR=str(Path(__file__).resolve().parents[1] / "vendor/mornye-extensions"))
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        signed_session_mobile._RATE_LIMITED_UNTIL.clear()

    def _run(self, request):
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend_mornye, "request", side_effect=request), \
             patch.object(backend_mornye.time, "sleep"):
            backend_mornye.run("https://open.spotify.com/track/x", Path(tmp), {"id": "j1", "service": "amazon"}, _Manager())

    def test_rate_limited_gateway_skips_mornye_without_requests(self):
        signed_session_mobile._RATE_LIMITED_UNTIL["zarz-v2"] = time.time() + 81000
        calls = []
        with self.assertRaisesRegex(backend_mornye.MornyeRateLimited, r"resets in about 22 h"):
            self._run(lambda *args, **kwargs: calls.append(args))
        self.assertEqual(calls, [])

    def test_running_job_is_cancelled_when_429_arrives(self):
        calls = []

        def request(method, path, payload=None, timeout=None):
            calls.append((method, path))
            if path == "/extensions":
                return {"providers": [{"provider": "ext:amazon", "installed": True}]}
            if path == "/downloads":
                return {"id": "m1"}
            # The provider got a 429 while the job was running.
            signed_session_mobile._RATE_LIMITED_UNTIL["zarz-v2"] = time.time() + 3600
            return {"status": "running"}

        with self.assertRaises(backend_mornye.MornyeRateLimited):
            self._run(request)
        self.assertEqual(calls[-1], ("POST", "/downloads/m1/cancel"))

    def test_short_wait_still_tries(self):
        signed_session_mobile._RATE_LIMITED_UNTIL["zarz-v2"] = time.time() + 30

        def request(method, path, payload=None, timeout=None):
            if path == "/extensions":
                return {"providers": [{"provider": "ext:amazon", "installed": True}]}
            if path == "/downloads":
                return {"id": "m1"}
            return {"status": "done"}

        self._run(request)


if __name__ == "__main__":
    unittest.main()
