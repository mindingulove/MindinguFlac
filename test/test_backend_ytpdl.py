import unittest
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import backend_ytpdl

# run() starts a YouTube Music lookup next to the yt-dlp search; keep it offline.
_ytmusic_patch = patch("backend_ytpdl._ytmusic_song_entries", return_value=[])
# Network-error retries pause for real; tests don't need to wait.
_retry_delay_patch = patch("backend_ytpdl._NETWORK_RETRY_DELAYS", (0, 0))


def setUpModule():
    _ytmusic_patch.start()
    _retry_delay_patch.start()


def tearDownModule():
    _ytmusic_patch.stop()
    _retry_delay_patch.stop()


class TestBackendYtpDl(unittest.TestCase):
    def test_slow_catalog_can_join_a_later_search(self):
        search = backend_ytpdl._YoutubeMusicSearch({}, enabled=True)
        search._done.wait(1)
        search._done = MagicMock()
        search._done.wait.side_effect = [False, True]
        self.assertEqual(search.take(have_results=True), [])
        search._done.wait.assert_called_once_with(0.5)
        search._entries = [{"id": "song"}]
        self.assertEqual(search.take(), [{"id": "song"}])
        self.assertEqual(search.take(), [])

    def test_missing_youtube_cookies_marks_job_for_login_notification(self):
        job = {"id": "job-id"}
        manager = MagicMock()

        backend_ytpdl._mark_youtube_login_required(job, manager)

        self.assertTrue(job["youtube_login_required"])
        self.assertEqual(job["youtube_login_url"], "https://www.youtube.com/")
        self.assertEqual(job["last_status"], "YouTube login required")
        manager._append_cache_event.assert_called_once()

    def test_youtube_metadata_requests_identity_encoding(self):
        self.assertEqual(
            backend_ytpdl._youtube_metadata_opts()["http_headers"]["Accept-Encoding"],
            "identity",
        )

    def test_quality_to_codec(self):
        self.assertEqual(backend_ytpdl._quality_to_codec("mp3"), "mp3")
        self.assertEqual(backend_ytpdl._quality_to_codec("m4a"), "m4a")
        self.assertEqual(backend_ytpdl._quality_to_codec("best"), "")
        self.assertEqual(backend_ytpdl._quality_to_codec(""), "")
        self.assertIn("has_drm!=true", backend_ytpdl._format_selector("best"))
        self.assertIn("has_drm!=true", backend_ytpdl._format_selector("m4a"))

    def test_resolved_youtube_url_builds_search_from_track_metadata(self):
        job = {
            "artist": "Pink Floyd",
            "title": "See Emily Play",
            "album": "Relics",
            "metadata": {},
        }

        self.assertEqual(
            backend_ytpdl._resolved_youtube_url(job),
            "ytsearch15:Pink Floyd See Emily Play Relics official audio",
        )

    def test_classical_profile_uses_existing_genre_metadata_only(self):
        classical_job = {
            "artist": "Antonio Vivaldi",
            "title": "L'Olimpiade, RV 725: Mentre dormi amor fomenti",
            "metadata": {"genres": ["Classical", "Baroque"]},
        }
        unclassified_job = {
            "artist": "Antonio Vivaldi",
            "title": "L'Olimpiade, RV 725: Mentre dormi amor fomenti",
            "metadata": {},
        }

        self.assertEqual(backend_ytpdl._ytpdl_search_profile(classical_job), "classical")
        self.assertEqual(backend_ytpdl._ytpdl_search_profile(unclassified_job), "default")

    def test_classical_youtube_query_uses_catalog_and_distinctive_terms(self):
        job = {
            "artist": "Antonio Vivaldi",
            "title": "L'Olimpiade, RV 725: Mentre dormi amor fomenti (Licida)",
            "album": "Vivaldi: L'Olimpiade, RV 725",
            "metadata": {"genre": "Classical"},
        }

        self.assertEqual(
            backend_ytpdl._youtube_search_query(job),
            "ytsearch15:Antonio Vivaldi 725 rv olimpiade mentre dormi amor fomenti licida 725 rv olimpiade",
        )

    def test_default_youtube_query_unchanged_for_unclassified_catalog_title(self):
        job = {
            "artist": "Antonio Vivaldi",
            "title": "L'Olimpiade, RV 725: Mentre dormi amor fomenti (Licida)",
            "album": "Vivaldi: L'Olimpiade, RV 725",
            "metadata": {},
        }

        self.assertEqual(
            backend_ytpdl._youtube_search_query(job),
            "ytsearch15:Antonio Vivaldi L'Olimpiade, RV 725: Mentre dormi amor fomenti (Licida) Vivaldi: L'Olimpiade, RV 725 official audio",
        )

    def test_youtube_query_falls_back_to_title_when_artist_is_missing(self):
        self.assertEqual(
            backend_ytpdl._youtube_search_query({
                "artist": "",
                "title": "Lamento della ninfa, SV 163 Amor, amor",
                "metadata": {},
            }),
            "ytsearch15:Lamento della ninfa, SV 163 Amor, amor official audio",
        )
        self.assertEqual(
            backend_ytpdl._youtube_search_query({
                "artist": "",
                "title": "Ciaccona (Antonio Falconiero ca. 1585-1656)",
                "metadata": {},
            }, clean=True),
            "ytsearch15:Ciaccona official audio",
        )

    def test_youtube_search_retries_without_browser_cookies_after_empty_results(self):
        calls = []

        class FakeYoutubeDL:
            def __init__(self, opts):
                self.opts = opts
                calls.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, target_url, download=False):
                if self.opts.get("cookiesfrombrowser"):
                    return {"entries": []}
                return {"entries": [{"title": "Song", "webpage_url": "https://www.youtube.com/watch?v=ok"}]}

        yt_dlp = MagicMock()
        yt_dlp.YoutubeDL = FakeYoutubeDL

        result = backend_ytpdl._extract_youtube_search_info(
            yt_dlp,
            "ytsearch15:Song official audio",
            {"ignoreerrors": True, "cookiesfrombrowser": ("safari",), "format": "bestaudio"},
        )

        self.assertEqual(len(result["entries"]), 1)
        self.assertFalse(calls[0]["ignoreerrors"])
        self.assertEqual(calls[0]["cookiesfrombrowser"], ("safari",))
        self.assertNotIn("cookiesfrombrowser", calls[1])
        self.assertNotIn("format", calls[0])

    @patch("backend_ytpdl._youtube_cookie_file", return_value="/tmp/youtube-cookies.txt")
    def test_youtube_cookie_file_is_added_to_opts(self, cookie_file):
        opts = {"quiet": True}

        self.assertTrue(backend_ytpdl._add_youtube_cookie_file(opts))
        self.assertEqual(opts["cookiefile"], "/tmp/youtube-cookies.txt")

    def test_youtube_cookie_file_checks_app_data_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cookie_path = Path(tmp) / "cookies.txt"
            cookie_path.write_text("# Netscape HTTP Cookie File\n.example\tTRUE\t/\tFALSE\t0\tSID\tvalue\n")

            with patch.dict("os.environ", {"MINDINGUFLAC_YOUTUBE_COOKIES": ""}, clear=False), \
                    patch("config.app_data_dir", return_value=Path(tmp)):
                self.assertEqual(backend_ytpdl._youtube_cookie_file(), str(cookie_path))

    def test_expired_youtube_auth_cookie_is_not_accepted(self):
        cookie = MagicMock()
        cookie.name = "LOGIN_INFO"
        cookie.domain = ".youtube.com"
        cookie.is_expired.return_value = True

        self.assertFalse(backend_ytpdl._has_youtube_auth_cookie([cookie]))

    def test_browser_cookie_import_does_not_require_a_browser_name(self):
        from http.cookiejar import Cookie, CookieJar

        cookies = CookieJar()
        cookies.set_cookie(Cookie(
            version=0, name="LOGIN_INFO", value="signed-in", port=None, port_specified=False,
            domain=".youtube.com", domain_specified=True, domain_initial_dot=True,
            path="/", path_specified=True, secure=True, expires=None, discard=False,
            comment=None, comment_url=None, rest={}, rfc2109=False,
        ))
        reader = MagicMock(return_value=cookies)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("backend_ytpdl._youtube_session_signed_out", return_value=False), \
                patch("backend_ytpdl.sys.platform", "darwin"), \
                patch("browser_cookie3.all_browsers", [reader]):
            cookie_path = backend_ytpdl.import_youtube_browser_cookies(Path(tmp) / "cookies.txt")
            self.assertIsNotNone(cookie_path)
            self.assertTrue(cookie_path.is_file())
            reader.assert_called_once_with(domain_name="youtube.com")
            self.assertEqual(cookie_path.stat().st_mode & 0o777, 0o600)

    def test_youtube_login_available_detects_signed_in_browser_cookies(self):
        from http.cookiejar import Cookie, CookieJar

        cookies = CookieJar()
        cookies.set_cookie(Cookie(
            version=0, name="LOGIN_INFO", value="signed-in", port=None, port_specified=False,
            domain=".youtube.com", domain_specified=True, domain_initial_dot=True,
            path="/", path_specified=True, secure=True, expires=None, discard=False,
            comment=None, comment_url=None, rest={}, rfc2109=False,
        ))
        reader = MagicMock(return_value=cookies)
        with patch("backend_ytpdl._youtube_cookie_file", return_value=""), \
                patch("backend_ytpdl._youtube_session_signed_out", return_value=False), \
                patch("backend_ytpdl.sys.platform", "darwin"), \
                patch("browser_cookie3.all_browsers", [reader]):
            self.assertTrue(backend_ytpdl.youtube_login_available())
            reader.assert_called_once_with(domain_name="youtube.com")

    def test_youtube_search_retries_without_cookie_file_after_empty_results(self):
        calls = []

        class FakeYoutubeDL:
            def __init__(self, opts):
                self.opts = opts
                calls.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, target_url, download=False):
                if self.opts.get("cookiefile"):
                    return {"entries": []}
                return {"entries": [{"title": "Song", "webpage_url": "https://www.youtube.com/watch?v=ok"}]}

        yt_dlp = MagicMock()
        yt_dlp.YoutubeDL = FakeYoutubeDL

        result = backend_ytpdl._extract_youtube_search_info(
            yt_dlp,
            "ytsearch15:Song official audio",
            {"ignoreerrors": True, "cookiefile": "/tmp/youtube-cookies.txt", "format": "bestaudio"},
        )

        self.assertEqual(len(result["entries"]), 1)
        self.assertEqual(calls[0]["cookiefile"], "/tmp/youtube-cookies.txt")
        self.assertNotIn("cookiefile", calls[1])
        self.assertNotIn("format", calls[0])

    def test_youtube_search_reports_real_extraction_error(self):
        class FakeYoutubeDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def extract_info(self, target_url, download=False):
                raise OSError("Failed to resolve www.youtube.com")

        yt_dlp = MagicMock()
        yt_dlp.YoutubeDL = FakeYoutubeDL

        with self.assertRaisesRegex(RuntimeError, "Failed to resolve www.youtube.com"):
            backend_ytpdl._extract_youtube_search_info(
                yt_dlp,
                "ytsearch15:Song official audio",
                {"ignoreerrors": True},
            )

    def test_video_youtube_query_prefers_official_video(self):
        self.assertEqual(
            backend_ytpdl._youtube_search_query({
                "artist": "Simply Red",
                "title": "For Your Babies",
                "album": "Stars",
                "quality": "video",
                "metadata": {},
            }),
            "ytsearch15:Simply Red For Your Babies official video",
        )

    @patch("db.get_youtube_video_override", return_value={"webpage_url": "https://www.youtube.com/watch?v=sOnqjkJTMaA"})
    def test_resolved_youtube_url_uses_video_override_for_video_quality(self, override):
        self.assertEqual(
            backend_ytpdl._resolved_youtube_url({
                "artist": "Michael Jackson",
                "title": "Thriller",
                "quality": "video",
                "metadata": {"spotify_id": "spotify-track-id"},
            }),
            "https://www.youtube.com/watch?v=sOnqjkJTMaA",
        )
        override.assert_called_once()

    def test_votify_video_fetch_uses_spotify_id_before_youtube(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            manager = MagicMock()
            manager._lock = MagicMock()
            manager._lock.__enter__.return_value = None
            manager._lock.__exit__.return_value = None
            job = {
                "id": "job-1",
                "quality": "video",
                "artist": "Jimi Hendrix",
                "title": "Voodoo Chile",
                "metadata": {"spotify_id": "7J1uxwnxfQLu4APicE5Rnj"},
            }

            def fake_run(args, **kwargs):
                produced = output_dir / "Jimi Hendrix - Voodoo Chile.mp4"
                produced.write_bytes(b"ftyp" + b"\0" * (128 * 1024))
                return MagicMock(returncode=0, stdout="", stderr="")

            with patch.object(backend_ytpdl, "_votify_command", return_value=["votify"]):
                with patch("subprocess.run", side_effect=fake_run) as run_cmd:
                    with patch("db.save_resolved_source"):
                        final = backend_ytpdl._try_votify_video(output_dir, job, manager)

        self.assertIsNotNone(final)
        self.assertEqual(final.name, "Jimi Hendrix - Voodoo Chile.mp4")
        self.assertIn("--prefer-video", run_cmd.call_args.args[0])

    def test_youtube_channel_search_query_uses_channel_filter_operator(self):
        self.assertEqual(
            backend_ytpdl._youtube_channel_search_query(
                "UC12345678901234567890",
                {
                    "artist": "Sabrina Carpenter",
                    "title": "Espresso",
                    "quality": "video",
                    "metadata": {},
                },
            ),
            "ytsearch12:Sabrina Carpenter Espresso official video channel:UC12345678901234567890",
        )
        self.assertEqual(
            backend_ytpdl._youtube_search_without_channel_filter(
                "ytsearch12:Sabrina Carpenter Espresso official video channel:UC12345678901234567890",
            ),
            "ytsearch12:Sabrina Carpenter Espresso official video",
        )

    def test_broad_youtube_query_drops_official_audio_constraint(self):
        self.assertEqual(
            backend_ytpdl._broad_youtube_search_query({
                "artist": "Claudio Monteverdi",
                "title": "Oblivion",
                "metadata": {},
            }),
            "ytsearch15:Claudio Monteverdi Oblivion",
        )

    def test_title_only_query_is_the_last_resort_for_empty_searches(self):
        # YouTube returns no entries for "Styx Babe" but lists Styx's video for "Babe".
        self.assertEqual(
            backend_ytpdl._title_only_youtube_search_query({
                "artist": "Styx",
                "title": "Babe",
                "metadata": {},
            }),
            "ytsearch15:Babe",
        )

    def test_title_only_scoring_does_not_reject_missing_artist_metadata(self):
        job = {
            "artist": "",
            "title": "Lamento della ninfa, SV 163 Amor, amor",
            "metadata": {"duration_ms": 250000},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Lamento della ninfa, SV 163: Amor, amor",
            "uploader": "Early Music Channel",
            "duration": 250,
            "webpage_url": "https://www.youtube.com/watch?v=match",
        }, job)

        self.assertGreaterEqual(score, 55)
        self.assertGreaterEqual(details["artist_score"], 50)
        self.assertEqual(details["artist_coverage"], 100)

    def test_classical_scoring_rejects_wrong_catalog_number(self):
        job = {
            "artist": "Antonio Vivaldi",
            "title": "L'Olimpiade, RV 725: Mentre dormi amor fomenti (Licida)",
            "metadata": {"genre": "Classical"},
        }
        search_info = {
            "entries": [
                {
                    "title": "La verità in cimento, RV 739: Mi vuoi tradir, lo so. Melindo, aria.",
                    "uploader": "Classical Archive",
                    "duration": 220,
                    "webpage_url": "https://www.youtube.com/watch?v=wrong",
                },
            ]
        }

        with self.assertRaisesRegex(RuntimeError, "confident YouTube match"):
            backend_ytpdl._best_youtube_search_match(search_info, job)

    def test_best_youtube_search_match_scores_candidates(self):
        job = {
            "artist": "Pink Floyd",
            "title": "See Emily Play",
            "metadata": {"duration_ms": 176000},
        }
        search_info = {
            "entries": [
                {
                    "title": "Random psych rock mix with See Emily Play",
                    "uploader": "Compilation Channel",
                    "duration": 3600,
                    "webpage_url": "https://www.youtube.com/watch?v=weak",
                },
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=strong",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=strong")
        self.assertGreater(details["score"], 80)
        self.assertGreater(details["source_score"], 80)

    def test_video_scoring_prefers_official_video_over_auto_generated_audio(self):
        job = {
            "artist": "Simply Red",
            "title": "For Your Babies",
            "quality": "video",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "For Your Babies",
                    "uploader": "Simply Red",
                    "description": "Provided to YouTube by Rhino\n\nFor Your Babies · Simply Red\n\nSong Book 1985-2010\n\nAuto-generated by YouTube.",
                    "duration": 257,
                    "channel_is_verified": True,
                    "webpage_url": "https://www.youtube.com/watch?v=nBJvUF5cNtk",
                },
                {
                    "title": "Simply Red - For Your Babies (Official Video)",
                    "uploader": "Simply Red",
                    "description": "Simply Red official music video for For Your Babies.",
                    "duration": 259,
                    "channel_is_verified": True,
                    "webpage_url": "https://www.youtube.com/watch?v=xv4HOh9uwLc",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=xv4HOh9uwLc")
        self.assertIn("official_video_title", details["video_match_reasons"])
        self.assertGreater(details["score"], 80)

    def test_video_scoring_accepts_official_4k_video_as_positive_signal(self):
        job = {
            "artist": "Michael Jackson",
            "title": "Thriller",
            "quality": "video",
            "metadata": {},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Michael Jackson - Thriller (Official 4K Video)",
            "uploader": "Michael Jackson",
            "duration": 822,
            "webpage_url": "https://www.youtube.com/watch?v=sOnqjkJTMaA",
        }, job)

        self.assertTrue(backend_ytpdl._candidate_is_confident(score, details))
        self.assertTrue(details["video_positive_signal"])
        self.assertIn("official_video_title", details["video_match_reasons"])

    def test_video_scoring_does_not_pre_reject_age_limited_official_video(self):
        job = {
            "artist": "Michael Jackson",
            "title": "Thriller",
            "quality": "video",
            "metadata": {},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Michael Jackson - Thriller (Official 4K Video)",
            "uploader": "Michael Jackson",
            "duration": 822,
            "age_limit": 18,
            "availability": "needs_auth",
            "webpage_url": "https://www.youtube.com/watch?v=sOnqjkJTMaA",
        }, job)

        self.assertGreater(score, 0)
        self.assertFalse(details.get("auth", False))
        self.assertTrue(backend_ytpdl._candidate_is_confident(score, details))

    def test_video_scoring_marks_mj_thriller_long_form_music_start(self):
        job = {
            "artist": "Michael Jackson",
            "title": "Thriller",
            "quality": "video",
            "metadata": {"duration_ms": 357000},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Michael Jackson - Thriller (Official 4K Video)",
            "uploader": "Michael Jackson",
            "duration": 822,
            "description": "Michael Jackson's official 4K music video for Thriller.",
            "webpage_url": "https://www.youtube.com/watch?v=sOnqjkJTMaA",
        }, job)

        self.assertTrue(backend_ytpdl._candidate_is_confident(score, details))
        self.assertEqual(details["video_start_offset"], 252)

    def test_video_download_ranges_use_music_start_and_track_duration(self):
        job = {
            "artist": "Michael Jackson",
            "title": "Thriller",
            "quality": "video",
            "metadata": {"duration_ms": 357000},
        }
        ranges = backend_ytpdl._video_download_ranges({"video_start_offset": 252}, job)

        self.assertIsNotNone(ranges)
        sections = list(ranges({"id": "sOnqjkJTMaA", "duration": 822}, MagicMock()))
        self.assertEqual(sections[0]["start_time"], 252)
        self.assertEqual(sections[0]["end_time"], 619)

    def test_video_scoring_rejects_static_official_audio_when_video_exists(self):
        job = {
            "artist": "Michael Jackson",
            "title": "P.Y.T. (Pretty Young Thing)",
            "quality": "video",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "Michael Jackson - P.Y.T. (Pretty Young Thing) (Official Audio)",
                    "uploader": "Michael Jackson",
                    "description": "Official Audio for P.Y.T. (Pretty Young Thing) by Michael Jackson",
                    "duration": 241,
                    "channel_is_verified": True,
                    "webpage_url": "https://www.youtube.com/watch?v=audio",
                },
                {
                    "title": "Michael Jackson P Y T Pretty Young Thing MUSIC VIDEO HD",
                    "uploader": "Quincy Lopez (Quin)",
                    "duration": 239,
                    "webpage_url": "https://www.youtube.com/watch?v=video",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)
        audio_score, audio_details = backend_ytpdl._score_youtube_candidate(search_info["entries"][0], job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=video")
        self.assertFalse(backend_ytpdl._candidate_is_confident(audio_score, audio_details))
        self.assertTrue(audio_details["video_static_audio"])

    def test_video_scoring_rejects_ai_or_fanmade_recreations(self):
        job = {
            "artist": "Michael Jackson",
            "title": "P.Y.T. (Pretty Young Thing)",
            "quality": "video",
            "metadata": {},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Michael Jackson - P.Y.T. (Pretty Young Thing) (AI Music Video)",
            "uploader": "Michael Jackson The Music",
            "description": "Michael Jackson fans made video.",
            "duration": 241,
            "channel_is_verified": False,
            "webpage_url": "https://www.youtube.com/watch?v=ai",
        }, job)

        self.assertFalse(backend_ytpdl._candidate_is_confident(score, details))
        self.assertTrue(details["video_unofficial_recreation"])
        self.assertIn("unofficial_recreation", details["video_match_reasons"])

    def test_best_youtube_search_match_accepts_official_video_on_label_channel(self):
        # The official music video is the correct song but lives on a label
        # channel whose name does not contain the artist. It must still pass.
        job = {
            "artist": "CeCe Peniston",
            "title": "Finally",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "CeCe Peniston - Finally (Official Music Video)",
                    "uploader": "A&M Records",
                    "duration": 250,
                    "webpage_url": "https://www.youtube.com/watch?v=official",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=official")
        self.assertGreaterEqual(details["source_score"], 35)

    def test_best_youtube_search_match_uses_description_artist_signal_for_vevo(self):
        job = {
            "artist": "CeCe Peniston",
            "title": "Finally",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "Finally",
                    "uploader": "MusicVEVO",
                    "description": "Music video by CeCe Peniston performing Finally. (C) 1991 A&M Records",
                    "duration": 250,
                    "webpage_url": "https://www.youtube.com/watch?v=vevo",
                },
                {
                    "title": "Finally",
                    "uploader": "Random Music",
                    "duration": 250,
                    "webpage_url": "https://www.youtube.com/watch?v=random",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=vevo")
        self.assertGreaterEqual(details["description_artist_coverage"], 100)
        self.assertGreaterEqual(details["source_score"], 80)

    def test_best_youtube_search_match_rejects_title_only_background_upload(self):
        job = {
            "artist": "Kevin MacLeod",
            "title": "Sneaky Snitch",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "Sneaky Snitch (Kevin MacLeod) - Background Music (HD)",
                    "uploader": "Gaming Sound FX",
                    "duration": 190,
                    "webpage_url": "https://www.youtube.com/watch?v=weak",
                },
            ]
        }

        with self.assertRaisesRegex(RuntimeError, "confident YouTube match"):
            backend_ytpdl._best_youtube_search_match(search_info, job)

    def test_best_youtube_search_match_rejects_untrusted_archive_upload(self):
        job = {
            "artist": "Kevin MacLeod",
            "title": "Sneaky Snitch",
            "metadata": {},
        }
        search_info = {
            "entries": [
                {
                    "title": "Kevin MacLeod ~ Sneaky Snitch",
                    "uploader": "EricArchive",
                    "duration": 190,
                    "webpage_url": "https://www.youtube.com/watch?v=archive",
                },
            ]
        }

        with self.assertRaisesRegex(RuntimeError, "confident YouTube match"):
            backend_ytpdl._best_youtube_search_match(search_info, job)

    def test_video_scoring_rejects_movie_length_candidate_even_with_matching_title(self):
        job = {
            "artist": "Jimi Hendrix",
            "title": "Voodoo Chile",
            "quality": "video",
            "metadata": {"duration_ms": 313000},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Jimi Hendrix Voodoo Chile - Full Movie",
            "uploader": "Movie Channel",
            "duration": 5400,
            "webpage_url": "https://www.youtube.com/watch?v=movie",
        }, job)

        self.assertEqual(score, -999)
        self.assertEqual(details["video_reject_reason"], "movie_or_documentary")

    def test_video_scoring_rejects_overlong_video_duration_without_movie_words(self):
        job = {
            "artist": "Jimi Hendrix",
            "title": "Voodoo Chile",
            "quality": "video",
            "metadata": {"duration_ms": 313000},
        }
        score, details = backend_ytpdl._score_youtube_candidate({
            "title": "Jimi Hendrix - Voodoo Chile Official Video",
            "uploader": "Jimi Hendrix",
            "duration": 2400,
            "webpage_url": "https://www.youtube.com/watch?v=longvid",
        }, job)

        self.assertEqual(score, -999)
        self.assertEqual(details["video_reject_reason"], "video_duration_mismatch")

    def test_best_youtube_search_match_avoids_drm_candidate(self):
        job = {
            "artist": "Pink Floyd",
            "title": "See Emily Play",
            "metadata": {"duration_ms": 176000},
        }
        search_info = {
            "entries": [
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=drm",
                    "has_drm": True,
                },
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=clear",
                },
            ]
        }

        url, details = backend_ytpdl._best_youtube_search_match(search_info, job)

        self.assertEqual(url, "https://www.youtube.com/watch?v=clear")
        self.assertFalse(details["drm"])

    @patch("ai_reranker.rank_candidates", return_value=[2, 1])
    @patch("ai_reranker.is_enabled", return_value=True)
    @patch("backend_ytpdl._youtube_ai_race_timeout", return_value=1)
    def test_youtube_ai_advisor_reorders_when_it_wins(self, race_timeout, is_enabled, rank_candidates):
        manager = MagicMock()
        manager.config.duck_model = "1"
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "artist": "Artist", "title": "Song", "album": "Album"}
        candidates = [
            ("https://www.youtube.com/watch?v=local", {"title": "Artist - Song", "uploader": "Artist", "score": 90}),
            ("https://www.youtube.com/watch?v=ai", {"title": "Artist - Song Official Audio", "uploader": "Artist", "score": 80}),
            ("https://www.youtube.com/watch?v=third", {"title": "Artist - Song live", "uploader": "Artist", "score": 70}),
        ]

        ordered = backend_ytpdl._ranked_youtube_matches_with_ai(candidates, job, manager)

        self.assertEqual(ordered[0][0], "https://www.youtube.com/watch?v=ai")
        self.assertEqual(ordered[1][0], "https://www.youtube.com/watch?v=local")

    @patch("ai_reranker.rank_candidates", return_value={
        "ranked_ids": [2, 1],
        "ranked_urls": [
            "https://www.youtube.com/watch?v=ai",
            "https://www.youtube.com/watch?v=local",
        ],
    })
    @patch("ai_reranker.is_enabled", return_value=True)
    @patch("backend_ytpdl._youtube_ai_race_timeout", return_value=1)
    def test_youtube_ai_advisor_uses_returned_urls(self, race_timeout, is_enabled, rank_candidates):
        manager = MagicMock()
        manager.config.duck_model = "1"
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "artist": "Artist", "title": "Song", "album": "Album"}
        candidates = [
            ("https://www.youtube.com/watch?v=local", {"title": "Artist - Song", "uploader": "Artist", "score": 90}),
            ("https://www.youtube.com/watch?v=ai", {"title": "Artist - Song Official Audio", "uploader": "Artist", "score": 80}),
            ("https://www.youtube.com/watch?v=third", {"title": "Artist - Song live", "uploader": "Artist", "score": 70}),
        ]

        ordered = backend_ytpdl._ranked_youtube_matches_with_ai(candidates, job, manager)

        self.assertEqual(ordered[0][0], "https://www.youtube.com/watch?v=ai")
        self.assertEqual(ordered[1][0], "https://www.youtube.com/watch?v=local")

    @patch("ai_reranker.rank_candidates", return_value=[2, 1])
    @patch("ai_reranker.is_enabled", return_value=True)
    @patch("backend_ytpdl._youtube_ai_race_timeout", return_value=0)
    def test_youtube_local_selector_wins_when_ai_is_late(self, race_timeout, is_enabled, rank_candidates):
        manager = MagicMock()
        manager.config.duck_model = "1"
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "artist": "Artist", "title": "Song", "album": "Album"}
        candidates = [
            ("https://www.youtube.com/watch?v=local", {"title": "Artist - Song", "uploader": "Artist", "score": 90}),
            ("https://www.youtube.com/watch?v=ai", {"title": "Artist - Song Official Audio", "uploader": "Artist", "score": 80}),
            ("https://www.youtube.com/watch?v=third", {"title": "Artist - Song live", "uploader": "Artist", "score": 70}),
        ]

        ordered = backend_ytpdl._ranked_youtube_matches_with_ai(candidates, job, manager)

        self.assertEqual(ordered, candidates)

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.m4a")])
    def test_android_run_uses_guest_youtube_without_ffmpeg(self, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {"id": "job-1", "quality": "best", "track": {}, "metadata": {}}
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        with patch.dict("os.environ", {"MINDINGUFLAC_ANDROID": "1"}, clear=False), \
                patch("backend_ytpdl._add_browser_youtube_cookies", return_value=False), \
                patch("backend_ytpdl._add_youtube_cookie_file", return_value=False), \
                patch("backend_ytpdl._ffmpeg_location", return_value=""):
            backend_ytpdl.run(output_dir, job, manager)

        yt_dlp_instance.download.assert_called_once()
        ydl_opts = yt_dlp_module.YoutubeDL.call_args.args[0]
        self.assertEqual(ydl_opts["format"], "bestaudio[has_drm!=true]/best[has_drm!=true]")
        self.assertEqual(ydl_opts["postprocessors"], [])
        self.assertFalse(ydl_opts["writethumbnail"])
        self.assertFalse(ydl_opts["addmetadata"])
        self.assertNotIn("youtube_login_required", job)
        self.assertEqual(job["provider_used"], "ytp-dl")
        self.assertEqual(job["library_path"], "/tmp/out/song.m4a")

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Pink Floyd See Emily Play official audio")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.webm")])
    def test_run_resolves_search_to_best_scored_candidate(self, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {
            "id": "job-1",
            "quality": "best",
            "artist": "Pink Floyd",
            "title": "See Emily Play",
            "metadata": {"duration_ms": 176000},
        }
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_instance.extract_info.return_value = {
            "entries": [
                {
                    "title": "Pink Floyd See Emily Play cover",
                    "uploader": "Some Cover Band",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=cover",
                },
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=official",
                },
            ]
        }
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        backend_ytpdl.run(output_dir, job, manager)

        yt_dlp_instance.extract_info.assert_any_call(
            "ytsearch15:Pink Floyd See Emily Play official audio",
            download=False,
        )
        search_opts = yt_dlp_module.YoutubeDL.call_args_list[-1].args[0]
        self.assertEqual(search_opts["extract_flat"], "in_playlist")
        yt_dlp_instance.download.assert_called_once_with(["https://www.youtube.com/watch?v=official"])
        self.assertEqual(job["resolved_url"], "https://www.youtube.com/watch?v=official")
        self.assertEqual(job["ytpdl_match"]["title"], "Pink Floyd - See Emily Play (Official Audio)")

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Styx Babe Cornerstone official audio")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.webm")])
    def test_youtube_music_songs_are_used_when_youtube_search_is_empty(self, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "quality": "best", "artist": "Styx", "title": "Babe",
               "metadata": {"duration_ms": 266000}}
        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_instance.extract_info.return_value = {"entries": []}
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module
        music = [
            {"title": "Babe (In the Style of Styx) [Karaoke Version]", "uploader": "A* Karaoke Jukebox - Topic",
             "duration": 239, "webpage_url": "https://www.youtube.com/watch?v=karaoke"},
            {"title": "Babe", "uploader": "Styx - Topic", "duration": 266,
             "webpage_url": "https://www.youtube.com/watch?v=ogicte-_dwA"},
        ]

        with patch("backend_ytpdl._ytmusic_song_entries", return_value=music), \
                patch("backend_ytpdl._add_youtube_cookie_file", return_value=False), \
                patch("backend_ytpdl._add_browser_youtube_cookies", return_value=False):
            backend_ytpdl.run(Path("/tmp/out"), job, manager)

        yt_dlp_instance.download.assert_called_once_with(["https://www.youtube.com/watch?v=ogicte-_dwA"])

    @patch("db.add_to_blacklist")
    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Madness Our House official audio")
    @patch("service_downloader._find_audio_files", return_value=[])
    def test_rate_limited_youtube_stops_without_cycling_or_blacklisting(self, find_audio_files, resolved_url, get_yt_dlp, add_to_blacklist):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "quality": "best", "artist": "Madness", "title": "Our House",
               "metadata": {"duration_ms": 200000}}
        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_instance.extract_info.return_value = {"entries": [
            {"title": f"Madness - Our House {n}", "uploader": "Madness", "duration": 200,
             "webpage_url": f"https://www.youtube.com/watch?v=v{n}"}
            for n in range(5)
        ]}
        yt_dlp_instance.download.side_effect = Exception(
            "ERROR: [youtube] v0: This content isn't available, try again later. "
            "The current session has been rate-limited by YouTube for up to an hour."
        )
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        with patch("backend_ytpdl._add_youtube_cookie_file", return_value=False), \
                patch("backend_ytpdl._add_browser_youtube_cookies", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "rate-limiting"):
                backend_ytpdl.run(Path("/tmp/out"), job, manager)

        # Only the first match is tried (at most once more without the saved session).
        tried = {call.args[0][0] for call in yt_dlp_instance.download.call_args_list}
        self.assertEqual(tried, {"https://www.youtube.com/watch?v=v0"})
        add_to_blacklist.assert_not_called()
        # The bare "Video unavailable" that follows a rate limit reads as one too.
        self.assertTrue(backend_ytpdl._youtube_rate_limited("ERROR: [youtube] v1: Video unavailable"))
        backend_ytpdl._youtube_rate_limit_cleared()

    @patch("db.add_to_blacklist")
    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Dido White Flag official audio")
    @patch("service_downloader._find_audio_files", return_value=[])
    def test_bare_unavailable_search_results_stop_after_two(self, find_audio_files, resolved_url, get_yt_dlp, add_to_blacklist):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "quality": "best", "artist": "Dido", "title": "White Flag",
               "metadata": {"duration_ms": 240000}}
        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_instance.params = {}
        yt_dlp_instance.extract_info.return_value = {"entries": [
            {"title": f"Dido - White Flag {n}", "uploader": "Dido", "duration": 240,
             "webpage_url": f"https://www.youtube.com/watch?v=w{n}"}
            for n in range(6)
        ]}
        yt_dlp_instance.download.side_effect = lambda urls: (_ for _ in ()).throw(
            Exception(f"ERROR: [youtube] {urls[0][-2:]}: Video unavailable"))
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        with patch("backend_ytpdl._add_youtube_cookie_file", return_value=False), \
                patch("backend_ytpdl._add_browser_youtube_cookies", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "rate-limiting"):
                backend_ytpdl.run(Path("/tmp/out"), job, manager)

        tried = [call.args[0][0] for call in yt_dlp_instance.download.call_args_list]
        self.assertEqual(len(set(tried)), 2)
        add_to_blacklist.assert_not_called()
        backend_ytpdl._youtube_rate_limit_cleared()

    def test_network_errors_are_retried_then_raised(self):
        calls = []

        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise RuntimeError("Unable to download API page: Failed to resolve 'www.youtube.com'")
            return "ok"

        self.assertEqual(backend_ytpdl._retry_on_network_error(flaky, delays=(0, 0)), "ok")
        self.assertEqual(len(calls), 3)

        def always_down():
            raise RuntimeError("Unable to download API page: timed out")

        with self.assertRaisesRegex(RuntimeError, "timed out"):
            backend_ytpdl._retry_on_network_error(always_down, delays=(0,))

        def real_error():
            calls.append(1)
            raise RuntimeError("Private video")

        calls.clear()
        with self.assertRaisesRegex(RuntimeError, "Private video"):
            backend_ytpdl._retry_on_network_error(real_error, delays=(0, 0))
        self.assertEqual(len(calls), 1)

    def test_rate_limit_flag_resets(self):
        backend_ytpdl._youtube_rate_limited("This content isn't available, try again later.")
        self.assertTrue(backend_ytpdl._youtube_rate_limited("ERROR: [youtube] v1: Video unavailable"))
        backend_ytpdl._youtube_rate_limit_cleared()
        self.assertFalse(backend_ytpdl._youtube_rate_limited("ERROR: [youtube] v1: Video unavailable"))

    @patch("ai_reranker.rank_candidates", return_value={
        "ranked_urls": [
            "https://www.youtube.com/watch?v=ai",
            "https://www.youtube.com/watch?v=local",
        ],
    })
    @patch("ai_reranker.is_enabled", return_value=True)
    @patch("backend_ytpdl._youtube_ai_race_timeout", return_value=1)
    def test_youtube_ai_advisor_accepts_url_only_response(self, race_timeout, is_enabled, rank_candidates):
        manager = MagicMock()
        manager.config.duck_model = "1"
        manager._append_cache_event = MagicMock()
        job = {"id": "job-1", "artist": "Artist", "title": "Song", "album": "Album"}
        candidates = [
            ("https://www.youtube.com/watch?v=local", {"title": "Artist - Song", "uploader": "Artist", "score": 90}),
            ("https://www.youtube.com/watch?v=ai", {"title": "Artist - Song Official Audio", "uploader": "Artist", "score": 80}),
            ("https://www.youtube.com/watch?v=third", {"title": "Artist - Song live", "uploader": "Artist", "score": 70}),
        ]

        ordered = backend_ytpdl._ranked_youtube_matches_with_ai(candidates, job, manager)

        self.assertEqual(ordered[0][0], "https://www.youtube.com/watch?v=ai")
        self.assertEqual(ordered[1][0], "https://www.youtube.com/watch?v=local")
        self.assertEqual(ordered[2][0], "https://www.youtube.com/watch?v=third")

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Sabrina Carpenter Espresso official video")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/video.mp4")])
    def test_run_video_search_uses_flat_candidate_extraction(self, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {
            "id": "job-1",
            "quality": "video",
            "artist": "Sabrina Carpenter",
            "title": "Espresso",
            "metadata": {"duration_ms": 176000},
        }
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()

        def extract_info(target, download=False, **kwargs):
            if target == "https://www.youtube.com/@sabrinacarpenter/videos":
                return {"channel_id": "UC12345678901234567890"}
            if target == "ytsearch15:Sabrina Carpenter Espresso official video":
                return {
                    "entries": [
                        {
                            "title": "Sabrina Carpenter - Espresso cover",
                            "uploader": "Cover Channel",
                            "duration": 176,
                            "channel_id": "UC00000000000000000000",
                            "webpage_url": "https://www.youtube.com/watch?v=cover",
                        },
                        {
                            "title": "Sabrina Carpenter - Espresso (Official Video)",
                            "uploader": "Sabrina Carpenter",
                            "duration": 176,
                            "channel_id": "UC12345678901234567890",
                            "channel_is_verified": True,
                            "webpage_url": "https://www.youtube.com/watch?v=official",
                        }
                    ]
                }
            self.fail(f"unexpected YouTube target: {target}")

        yt_dlp_instance.extract_info.side_effect = extract_info
        yt_dlp_instance.download.return_value = 0
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module
        backend_ytpdl._YOUTUBE_CHANNEL_ID_CACHE.clear()

        backend_ytpdl.run(output_dir, job, manager)

        searched_targets = [call.args[0] for call in yt_dlp_instance.extract_info.call_args_list]
        self.assertIn("ytsearch15:Sabrina Carpenter Espresso official video", searched_targets)
        search_opts = yt_dlp_module.YoutubeDL.call_args_list[-1].args[0]
        self.assertEqual(search_opts["extract_flat"], "in_playlist")
        ydl_opts = yt_dlp_module.YoutubeDL.call_args_list[-2].args[0]
        self.assertNotIn("player_client", ydl_opts["extractor_args"].get("youtube", {}))
        yt_dlp_instance.download.assert_called_once_with(["https://www.youtube.com/watch?v=official"])
        self.assertEqual(job["resolved_url"], "https://www.youtube.com/watch?v=official")

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="https://www.youtube.com/watch?v=8KWf_-ofYgI&list=PLFAcddgaFN8zqIJrTakvM9qWnR7iIrXnj")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.webm")])
    @patch("db.add_to_blacklist")
    def test_run_rejects_mismatched_direct_youtube_url_and_searches(self, add_to_blacklist, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {
            "id": "job-1",
            "quality": "best",
            "artist": "Michael Jackson",
            "title": "Thriller",
            "metadata": {},
            "track": {
                "youtube_url": "https://www.youtube.com/watch?v=8KWf_-ofYgI&list=PLFAcddgaFN8zqIJrTakvM9qWnR7iIrXnj",
            },
        }
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()

        def extract_info(target, download=False):
            if target.startswith("https://www.youtube.com/watch?v=8KWf_-ofYgI"):
                return {
                    "title": "Wanna Be Startin' Somethin'",
                    "uploader": "Michael Jackson",
                    "description": "Provided to YouTube by Epic\n\nWanna Be Startin' Somethin' · Michael Jackson\n\nThriller\n\nAuto-generated by YouTube.",
                    "duration": 363,
                    "webpage_url": "https://www.youtube.com/watch?v=8KWf_-ofYgI",
                }
            self.assertTrue(target.startswith("ytsearch15:Michael Jackson Thriller"))
            return {
                "entries": [
                    {
                        "title": "Michael Jackson - Thriller (Official 4K Video)",
                        "uploader": "Michael Jackson",
                        "description": "Michael Jackson's official 4K music video for Thriller",
                        "duration": 822,
                        "webpage_url": "https://www.youtube.com/watch?v=sOnqjkJTMaA",
                    },
                ]
            }

        yt_dlp_instance.extract_info.side_effect = extract_info
        yt_dlp_instance.download.return_value = 0
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        backend_ytpdl.run(output_dir, job, manager)

        yt_dlp_instance.download.assert_called_once_with(["https://www.youtube.com/watch?v=sOnqjkJTMaA"])
        self.assertEqual(job["resolved_url"], "https://www.youtube.com/watch?v=sOnqjkJTMaA")
        self.assertEqual(job["ytpdl_match"]["title"], "Michael Jackson - Thriller (Official 4K Video)")
        add_to_blacklist.assert_not_called()

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Pink Floyd See Emily Play official audio")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.webm")])
    @patch("db.add_to_blacklist")
    @patch("db.is_blacklisted", return_value=False)
    def test_run_falls_back_when_first_candidate_unavailable(self, is_blacklisted, add_to_blacklist, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {
            "id": "job-1",
            "quality": "best",
            "artist": "Pink Floyd",
            "title": "See Emily Play",
            "metadata": {"duration_ms": 176000},
        }
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()
        yt_dlp_instance.extract_info.return_value = {
            "entries": [
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=unavailable",
                },
                {
                    "title": "Pink Floyd - See Emily Play (Official Audio)",
                    "uploader": "Pink Floyd - Topic",
                    "duration": 176,
                    "webpage_url": "https://www.youtube.com/watch?v=playable",
                },
            ]
        }
        yt_dlp_instance.download.side_effect = [
            Exception("This video is not available"),
            None,
        ]
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        backend_ytpdl.run(output_dir, job, manager)

        self.assertEqual(yt_dlp_instance.download.call_count, 2)
        self.assertEqual(
            yt_dlp_instance.download.call_args_list[0].args[0],
            ["https://www.youtube.com/watch?v=unavailable"],
        )
        self.assertEqual(
            yt_dlp_instance.download.call_args_list[1].args[0],
            ["https://www.youtube.com/watch?v=playable"],
        )
        self.assertEqual(job["resolved_url"], "https://www.youtube.com/watch?v=playable")
        self.assertEqual(job["provider_used"], "ytp-dl")

    @patch("backend_ytpdl._get_yt_dlp")
    @patch("backend_ytpdl._resolved_youtube_url", return_value="ytsearch15:Claudio Monteverdi Oblivion official audio")
    @patch("service_downloader._find_audio_files", return_value=[Path("/tmp/out/song.webm")])
    def test_run_uses_broad_search_when_official_queries_return_no_candidates(self, find_audio_files, resolved_url, get_yt_dlp):
        manager = MagicMock()
        manager._cancel_flags = set()
        manager._append_cache_event = MagicMock()

        job = {
            "id": "job-1",
            "quality": "best",
            "artist": "Claudio Monteverdi",
            "title": "Oblivion",
            "metadata": {},
        }
        output_dir = Path("/tmp/out")

        yt_dlp_module = MagicMock()
        yt_dlp_instance = MagicMock()

        def extract_info(query, download=False):
            if "official audio" in query:
                return {"entries": []}
            return {
                "entries": [
                    {
                        "title": "Claudio Monteverdi - Oblivion",
                        "uploader": "Early Music Channel",
                        "duration": 180,
                        "webpage_url": "https://www.youtube.com/watch?v=broad",
                    }
                ]
            }

        yt_dlp_instance.extract_info.side_effect = extract_info
        yt_dlp_instance.download.return_value = 0
        yt_dlp_module.YoutubeDL.return_value.__enter__.return_value = yt_dlp_instance
        get_yt_dlp.return_value = yt_dlp_module

        backend_ytpdl.run(output_dir, job, manager)

        self.assertEqual(
            yt_dlp_instance.extract_info.call_args_list[-1].args[0],
            "ytsearch15:Claudio Monteverdi Oblivion",
        )
        yt_dlp_instance.download.assert_called_once_with(["https://www.youtube.com/watch?v=broad"])
        self.assertEqual(job["resolved_url"], "https://www.youtube.com/watch?v=broad")
        self.assertEqual(job["provider_used"], "ytp-dl")


if __name__ == "__main__":
    unittest.main()
