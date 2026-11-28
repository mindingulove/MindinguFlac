"""Real upstream REST contract plus the narrowly retained metadata fallback."""
import asyncio
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import requests

import backend_mornye
import mornye_bridge
import mornye_runtime
from local_metadata import lyrics


class MornyeRoutingTests(unittest.TestCase):
    def test_js_provider_starts_with_finder_path_using_packaged_node(self):
        import importlib.util
        import shutil
        import sys
        from mornye.extensions.runtime import JSRuntime
        spec = importlib.util.find_spec("playwright")
        if not spec or not spec.origin:
            self.skipTest("Playwright Node driver is not installed")
        driver = Path(spec.origin).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
        if not driver.is_file():
            self.skipTest("Packaged Node driver is not available")
        with tempfile.TemporaryDirectory(prefix="mornye node test ") as tmp:
            extension = Path(tmp) / "index.js"
            extension.write_text('registerExtension({ ping: function() { return "ready"; } });')
            with patch.dict(os.environ, {"PATH": "/usr/bin:/bin", "MINDINGUFLAC_ANDROID": "0"}), \
                    patch.object(sys, "_MEIPASS", str(Path(spec.origin).parent.parent), create=True):
                selected = mornye_runtime._configure_node_runtime()
                self.assertEqual(selected, driver)
                self.assertEqual(Path(shutil.which("node")), driver)
                runtime = JSRuntime(extension)
                try:
                    runtime.start()
                    self.assertEqual(runtime.call("ping"), "ready")
                finally:
                    runtime.stop()

    def test_android_does_not_adopt_a_desktop_node_driver(self):
        with patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "1"}), \
                patch.object(mornye_runtime.shutil, "which") as which:
            self.assertIsNone(mornye_runtime._configure_node_runtime())
            which.assert_not_called()

    def test_track_results_survive_uncovered_category_failure_and_api_limit_is_valid(self):
        client = mornye_bridge.SpotifyMetadataClient()
        client._sdk_instance = SimpleNamespace(search_async=AsyncMock(side_effect=RuntimeError("category unavailable")))
        with patch.object(mornye_runtime, "request", return_value={"tracks": [{"id": "123", "title": "Song"}]}) as request:
            result = asyncio.run(client.search_async("pink floyd", limit=100))
        self.assertEqual(result["tracks"][0].id, "123")
        self.assertEqual(result["artists"], [])
        self.assertEqual(request.call_args.kwargs["params"]["limit"], 50)

    def test_existing_extensions_are_copied_once_without_overwriting(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            old = home / ".spotiflac/extensions/tidal-web"
            old.mkdir(parents=True)
            (old / "manifest.json").write_text(json.dumps({"name": "tidal-web"}))
            (old / "index.js").write_text("existing installed provider")
            root = Path(tmp) / "app"
            root.mkdir()
            with patch.object(Path, "home", return_value=home):
                mornye_runtime._adopt_installed_extensions(root)
                destination = root / "extensions/tidal-web/index.js"
                self.assertEqual(destination.read_text(), "existing installed provider")
                destination.write_text("newer app copy")
                mornye_runtime._adopt_installed_extensions(root)
                self.assertEqual(destination.read_text(), "newer app copy")
                self.assertEqual((old / "index.js").read_text(), "existing installed provider")

    def test_desktop_seeds_missing_and_updates_older_extensions(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            tidal = target / "tidal-web"
            tidal.mkdir()
            (tidal / "manifest.json").write_text(json.dumps({"version": "1.0.0"}))
            mornye_runtime._seed_desktop_extensions(target)
            self.assertTrue((target / "utilities" / "utilities.py").is_file())
            self.assertEqual(json.loads((tidal / "manifest.json").read_text())["version"], "1.2.17")
            (tidal / "manifest.json").write_text(json.dumps({"version": "999.0.0"}))
            mornye_runtime._seed_desktop_extensions(target)
            self.assertEqual(json.loads((tidal / "manifest.json").read_text())["version"], "999.0.0")

    def test_existing_artist_endpoint_prefers_mornye_profile_fields(self):
        import music_metadata
        client = SimpleNamespace(get_artist_profile_async=AsyncMock(return_value={
            "profile": {"name": "Duran Duran", "biography": "Mornye biography"},
            "stats": {"listeners": 1234}, "avatar": "https://artist-image",
        }))
        with patch.object(music_metadata, "_get_spotify_client", return_value=client):
            result = music_metadata._load_artist_about("artist")
        self.assertEqual(result["biography"], "Mornye biography")
        self.assertEqual(result["monthly_listeners"], 1234)
        client.get_artist_profile_async.assert_awaited_once_with("artist")

    def test_artist_uses_mornye_when_function_exists(self):
        client = mornye_bridge.SpotifyMetadataClient()
        client._sdk_instance = SimpleNamespace(get_artist_profile_async=AsyncMock(return_value={"id": "artist"}))
        with patch("local_metadata.artist_profile.fetch_artist_profile", new_callable=AsyncMock) as fallback:
            self.assertEqual(asyncio.run(client.get_artist_profile_async("artist")), {"id": "artist"})
        client._sdk_instance.get_artist_profile_async.assert_awaited_once_with("artist")
        fallback.assert_not_called()

    def test_missing_artist_function_uses_retained_profile_parser(self):
        client = mornye_bridge.SpotifyMetadataClient()
        query = Mock(return_value={"data": {"artistUnion": {"profile": {"name": "Duran Duran", "biography": {"text": "<b>Band</b>"}},
                     "stats": {"monthlyListeners": 123}, "visuals": {"avatarImage": {"sources": [{"url": "https://image"}]}}}}})
        client._sdk_instance = SimpleNamespace(web_client=SimpleNamespace(query=query))
        result = asyncio.run(client.get_artist_profile_async("artist"))
        self.assertEqual(result["profile"]["name"], "Duran Duran")
        self.assertEqual(result["profile"]["biography"], "Band")
        self.assertEqual(result["stats"]["listeners"], 123)
        self.assertEqual(result["avatar"], "https://image")

    def test_lyrics_use_mornye_when_function_exists(self):
        with patch("mornye.core.lyrics.fetch_lyrics_async", new_callable=AsyncMock, return_value=("[00:01]Words", "lrclib")) as upstream, \
                patch.object(lyrics, "_fetch_lyrics_async", new_callable=AsyncMock) as fallback:
            result = asyncio.run(lyrics.fetch_lyrics_async(track_name="Song", artist_name="Artist"))
        self.assertEqual(result, ("[00:01]Words", "lrclib"))
        upstream.assert_awaited_once_with(track_name="Song", artist_name="Artist")
        fallback.assert_not_called()

    def test_missing_lyrics_function_uses_local_port(self):
        with patch("mornye.core.lyrics.fetch_lyrics_async", None), \
                patch.object(lyrics, "_fetch_lyrics_async", new_callable=AsyncMock, return_value=("Words", "lrclib")) as fallback:
            self.assertEqual(asyncio.run(lyrics.fetch_lyrics_async(track_name="Song", artist_name="Artist")), ("Words", "lrclib"))
        fallback.assert_awaited_once()

    def test_track_metadata_uses_resolve_api_and_preserves_isrc(self):
        client = mornye_bridge.SpotifyMetadataClient()
        client._sdk_instance = SimpleNamespace(get_track_async=AsyncMock(return_value=SimpleNamespace(
            id="123", album_id="compilation-album", album_artist="Various Artists")))
        with patch.object(mornye_runtime, "request", return_value={"tracks": [{"id": "123", "title": "Song", "isrc": "ISRC123"}]}) as request:
            result = asyncio.run(client.get_track_async("123"))
        self.assertEqual(result.isrc, "ISRC123")
        self.assertEqual(result.album_id, "compilation-album")
        request.assert_called_once_with("POST", "/resolve", payload={"url": "spotify:track:123"})

    def test_album_resolve_retains_requested_album_id_and_various_artist(self):
        client = mornye_bridge.SpotifyMetadataClient()
        with patch.object(mornye_runtime, "request", return_value={"name": "Hits Of The 90s", "tracks": [
            {"id": "one-of-us", "artists": "Joan Osborne", "album_artist": "Various Artists"}]}):
            info, tracks = asyncio.run(client.get_album_tracks_async("compilation-album"))
        self.assertEqual(info["artist"], "Various Artists")
        self.assertEqual(tracks[0].album_id, "compilation-album")

    def test_provider_job_uses_rest_output_directory_and_polls(self):
        manager = SimpleNamespace(_lock=threading.Lock(), _cancel_flags=set(), _append_cache_event=Mock())
        job = {"id": "local", "service": "tidal", "quality": "LOSSLESS"}
        responses = [{"providers": [{"provider": "ext:qobuz-py", "installed": True}, {"provider": "ext:tidal-py", "installed": True}]},
                     {"id": "remote"}, {"status": "done"}]
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend_mornye, "request", side_effect=responses) as request:
            backend_mornye.run("spotify:track:123", Path(tmp), job, manager)
            payload = request.call_args_list[1].kwargs["payload"]
            self.assertEqual(payload["output_dir"], str(Path(tmp).resolve()))
            self.assertEqual(payload["services"][0], "ext:tidal-py")
        self.assertEqual(job["mornye_job_id"], "remote")

    def test_android_uses_only_the_selected_provider(self):
        manager = SimpleNamespace(_lock=threading.Lock(), _cancel_flags=set(), _append_cache_event=Mock())
        providers = {"providers": [{"provider": "ext:amazon", "installed": True}, {"provider": "ext:deezer", "installed": True},
                                   {"provider": "ext:tidal-web", "installed": True}]}
        for service, expected in (("tidal", ["ext:tidal-web"]), ("pandora", ["ext:amazon", "ext:deezer", "ext:tidal-web"])):
            job = {"id": "local", "service": service}
            with tempfile.TemporaryDirectory() as tmp, \
                    patch.dict(os.environ, {"MINDINGUFLAC_ANDROID": "1"}), \
                    patch.object(backend_mornye, "request", side_effect=[providers, {"id": "remote"}, {"status": "done"}]) as request:
                backend_mornye.run("spotify:track:123", Path(tmp), job, manager)
            self.assertEqual(request.call_args_list[1].kwargs["payload"]["services"], expected)

    def test_android_user_download_retries_a_paused_verification(self):
        manager = SimpleNamespace(_lock=threading.Lock(), _cancel_flags=set(), _append_cache_event=Mock())
        providers = {"providers": [{"provider": "ext:amazon", "installed": True}]}
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / "signed_sessions"
            sessions.mkdir()
            pause = sessions / ".zarz-v2-89eebe525a30.auth-backoff.json"
            env = {"MINDINGUFLAC_ANDROID": "1", "MORNYE_DATA_DIR": tmp}
            pause.write_text("{}")
            with patch.dict(os.environ, env), patch.object(backend_mornye, "request", side_effect=[
                    providers, {"id": "remote"}, {"status": "done"}]):
                backend_mornye.run("spotify:track:123", Path(tmp) / "out", {"id": "a", "service": "amazon"}, manager)
            self.assertFalse(pause.exists())

            pause.write_text("{}")
            with patch.dict(os.environ, env), patch.object(backend_mornye, "request", side_effect=[
                    providers, {"id": "remote"}, {"status": "failed", "error": "All providers failed"}]):
                with self.assertRaisesRegex(RuntimeError, "verification did not complete"):
                    backend_mornye.run("spotify:track:123", Path(tmp) / "out",
                                       {"id": "b", "service": "amazon", "prefetch": True}, manager)
            self.assertTrue(pause.exists())

    def test_cancel_is_forwarded_to_upstream_job(self):
        manager = SimpleNamespace(_lock=threading.Lock(), _cancel_flags={"local"}, _append_cache_event=Mock())
        job = {"id": "local", "service": "tidal"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend_mornye, "request", side_effect=[
            {"providers": [{"provider": "ext:tidal-py", "installed": True}]}, {"id": "remote"}, {"status": "cancelled"},
        ]) as request:
            backend_mornye.run("spotify:track:123", Path(tmp), job, manager)
        self.assertEqual(request.call_args_list[-1].args, ("POST", "/downloads/remote/cancel"))


class EmbeddedMornyeContractTests(unittest.TestCase):
    def test_api_starts_with_native_file_logging_without_terminal_methods(self):
        class FileWriter:
            def write(self, text):
                pass
            def flush(self):
                pass
        mornye_runtime.stop()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"MINDINGUFLAC_DATA_DIR": tmp}), \
                patch("sys.stdout", FileWriter()), patch("sys.stderr", FileWriter()):
            try:
                self.assertEqual(mornye_runtime.request("GET", "/info")["name"], "Mornye")
            finally:
                mornye_runtime.stop()

    def test_real_api_health_auth_resolve_shutdown_and_restart(self):
        from mornye.core.spotify_metadata import SpotifyMetadataClient
        track = SimpleNamespace(id="123", title="Song", artists="Artist", album="Album", isrc="ISRC123", duration_ms=120000)
        mornye_runtime.stop()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"MINDINGUFLAC_DATA_DIR": tmp}), \
                patch.object(SpotifyMetadataClient, "get_url_async", new_callable=AsyncMock, return_value=("Song", [track], "", {})):
            try:
                info = mornye_runtime.request("GET", "/info")
                self.assertEqual(info["api_version"], "v1")
                self.assertTrue(info["authenticated"])
                base = mornye_runtime.start()
                self.assertTrue(base.startswith("http://127.0.0.1:"))
                self.assertEqual(requests.get(base + "/info", timeout=2).status_code, 401)
                result = mornye_runtime.request("POST", "/resolve", payload={"url": "spotify:track:123"})
                self.assertEqual(result["tracks"][0]["isrc"], "ISRC123")
                self.assertEqual(result["tracks"][0]["duration_ms"], 120000)
                mornye_runtime.stop()
                self.assertIsNone(mornye_runtime._server)
                self.assertEqual(mornye_runtime.request("GET", "/info")["name"], "Mornye")
            finally:
                mornye_runtime.stop()
