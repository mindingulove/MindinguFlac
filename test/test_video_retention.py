import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
import backend_video
import video_motion
from config import AppConfig


class VideoRetentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            patch.object(app, "VIDEO_FILES_DIR", root / "videos"),
            patch.object(app, "VIDEO_TEMP_DIR", root / "videos" / "temporary"),
            patch.object(app, "OFFLINE_VIDEO_DIR", root / "offline"),
            patch.object(app, "app_config", SimpleNamespace(cache_videos=False, music_dir=root, cache_dir=root)),
        ]
        for item in self.patches:
            item.start()
        self.identity = {"artist": "Artist", "title": "Song", "album": "Album", "track_key": "source"}
        self.key = app._video_cache_key(self.identity)

    def tearDown(self):
        app._video_fetch_jobs.clear()
        app._video_fetch_discard.clear()
        app._video_fetch_offline.clear()
        app._video_fetch_errors.clear()
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def download(self):
        def fetch(identity, path, **kwargs):
            path.write_bytes(b"x" * 70000)
            return True
        with patch.object(backend_video, "fetch_clip_to_path", side_effect=fetch):
            app._download_youtube_video_bg(self.identity, self.key)

    def test_default_is_off_and_round_trips(self):
        self.assertFalse(AppConfig.from_public_dict({}).cache_videos)
        self.assertTrue(AppConfig.from_public_dict({"cache_videos": True}).public_dict()["cache_videos"])

    def test_release_deletes_temporary_video_and_pending_download(self):
        self.download()
        path = app.VIDEO_TEMP_DIR / f"{self.key}.mp4"
        self.assertTrue(path.exists())
        app._release_video(self.identity)
        self.assertFalse(path.exists())
        app._video_fetch_jobs[self.key] = "downloading"
        app._release_video(self.identity)
        self.download()
        self.assertFalse(path.exists())

    def test_cache_enabled_retains_video(self):
        app.app_config.cache_videos = True
        self.download()
        path = app.VIDEO_FILES_DIR / f"{self.key}.mp4"
        app._release_video(self.identity)
        self.assertTrue(path.exists())

    def test_offline_save_survives_release_and_offline_identity(self):
        app._video_fetch_offline[self.key] = app._offline_video_path(self.identity)
        app._video_fetch_discard.add(self.key)
        self.download()
        self.assertFalse((app.VIDEO_TEMP_DIR / f"{self.key}.mp4").exists())
        offline = {**self.identity, "track_key": "offline:different", "offline": True}
        with patch.object(video_motion, "cached_file_preview", return_value={"status": "moving"}), \
                patch.object(app, "_video_clip_details", return_value={}):
            result = app._get_video_fetch(offline)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(Path(result["path"]), app._offline_video_path(self.identity))
        app._release_video(self.identity)
        self.assertTrue(Path(result["path"]).exists())


if __name__ == "__main__":
    unittest.main()
