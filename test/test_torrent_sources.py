import unittest
import json
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import torrent_sources


class ProviderRecoveryTests(unittest.TestCase):
    def setUp(self):
        torrent_sources._http_cooldowns.clear()
        torrent_sources._torlock_feeds.clear()

    def tearDown(self):
        torrent_sources._http_cooldowns.clear()
        torrent_sources._torlock_feeds.clear()

    def test_blocked_host_skipped_until_cooldown_expires_with_diagnostics(self):
        url = "https://example.invalid/search/one"
        other = "https://example.invalid/search/two"
        with patch.object(torrent_sources.time, "monotonic", return_value=100) as clock, \
                patch.object(torrent_sources.urllib.request, "urlopen", side_effect=HTTPError(
                    url, 403, "Forbidden", {}, None,
                )) as request:
            with self.assertRaises(HTTPError):
                torrent_sources._http(url)

            def search():
                try:
                    torrent_sources._http(other)
                except HTTPError:
                    return []

            rows, failures = torrent_sources.search_with_diagnostics(search)
            self.assertEqual(rows, [])
            self.assertEqual(failures, ["example.invalid HTTP 403"])
            self.assertEqual(request.call_count, 1)
            clock.return_value = 161
            with self.assertRaises(HTTPError):
                torrent_sources._http(other)
            self.assertEqual(request.call_count, 2)

    def test_404_skips_only_same_url_and_does_not_extend_cooldown(self):
        url = "https://example.invalid/search/one"
        other = "https://example.invalid/search/two"
        with patch.object(torrent_sources.time, "monotonic", return_value=100) as clock, \
                patch.object(torrent_sources.urllib.request, "urlopen", side_effect=HTTPError(
                    url, 404, "Not Found", {}, None,
                )) as request:
            with self.assertRaises(HTTPError):
                torrent_sources._http(url)
            clock.return_value = 200
            with self.assertRaises(HTTPError):
                torrent_sources._http(url)
            self.assertEqual(request.call_count, 1)
            with self.assertRaises(HTTPError):
                torrent_sources._http(other)
            self.assertEqual(request.call_count, 2)
            clock.return_value = 401
            with self.assertRaises(HTTPError):
                torrent_sources._http(url)
            self.assertEqual(request.call_count, 3)

    def test_knaben_uses_canonical_get_api_and_preserves_query(self):
        payload = {"hits": [{
            "title": "Example release", "hash": "1" * 40,
            "seeders": 7, "peers": 2, "bytes": 512,
            "category": "Audio / Lossless", "cachedOrigin": "Example tracker",
        }]}
        with patch.object(torrent_sources, "_http", return_value=json.dumps(payload)) as http:
            rows = torrent_sources.search_knaben("Example & release", timeout=3)

        args, kwargs = http.call_args
        url = urlsplit(args[0])
        self.assertEqual(url.netloc, "api.knaben.org")
        self.assertEqual(url.path, "/v2/search")
        self.assertEqual(parse_qs(url.query), {
            "q": ["Example & release"], "o": ["seeders"], "d": ["desc"], "s": ["50"],
        })
        self.assertNotIn("data", kwargs)
        self.assertEqual(rows[0]["source"], "knaben:Example tracker")
        self.assertEqual(rows[0]["category"], "audio")
        self.assertEqual(rows[0]["seeders"], 7)

    def test_retired_provider_options_use_working_api_without_query_flags(self):
        for provider, search in (
            ("kickass", torrent_sources.search_kickass),
        ):
            with self.subTest(provider=provider):
                with patch.object(torrent_sources, "search_knaben", return_value=[{
                    "title": "Example", "source": "knaben:example",
                }]) as fallback:
                    rows = search("Example release", timeout=2)
                fallback.assert_called_once_with("Example release", 2)
                self.assertEqual(rows[0]["source"], "knaben:example")
                self.assertEqual(rows[0]["fallback_for"], provider)


    def test_torlock_errors_recover_without_using_dead_mirrors(self):
        for code in (403, 404):
            with self.subTest(code=code):
                with patch.object(torrent_sources, "_http", side_effect=HTTPError(
                    "https://example.invalid", code, "Unavailable", {}, None,
                )) as http, patch.object(torrent_sources, "search_knaben", return_value=[{
                    "source": "knaben:example",
                }]):
                    rows = torrent_sources.search_torlock(f"Example {code}", timeout=2)
                self.assertEqual(http.call_count, 1)
                self.assertEqual(urlsplit(http.call_args.args[0]).path, "/torznab/api")
                self.assertEqual(rows[0]["fallback_for"], "torlock")

    def test_unavailable_fallback_returns_empty_without_raising(self):
        with patch.object(torrent_sources, "_http", side_effect=OSError("Offline")):
            self.assertEqual(torrent_sources.search_torlock("Example", timeout=1), [])

    def test_empty_queries_make_no_requests(self):
        with patch.object(torrent_sources, "_http") as http:
            for search in (torrent_sources.search_knaben, torrent_sources.search_torlock):
                self.assertEqual(search("  "), [])
            http.assert_not_called()


class LimeTorrentsTests(unittest.TestCase):
    def test_limetorrents_listing_parser_reads_music_rows(self):
        page = """
        <table>
          <tr bgcolor="#F4F4F4"><td class="tdleft"><div class="tt-name">
            <a href="http://itorrents.net/torrent/8CE081FF6E4719A68D0376A8EE3AA7C4F4BB00AF.torrent?title=Example" rel="nofollow"></a>
            <a href="/Example-Artist--Example-Song-torrent-210717.html">Example Artist - Example Song</a>
          </div></td>
          <td class="tdnormal">1 Year+ - in Music</td>
          <td class="tdnormal">14.17 MB</td>
          <td class="tdseed">12</td>
          <td class="tdleech">3</td></tr>
        </table>
        """

        rows = torrent_sources._limetorrents_parse_listing(page)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Example Artist - Example Song")
        self.assertEqual(rows[0]["seeders"], 12)
        self.assertEqual(rows[0]["leechers"], 3)
        self.assertEqual(rows[0]["size"], "14.17 MB")
        self.assertEqual(rows[0]["source"], "limetorrents")
        self.assertEqual(rows[0]["category"], "audio")
        self.assertIn("8CE081FF6E4719A68D0376A8EE3AA7C4F4BB00AF", rows[0]["magnet"])
        self.assertIn("itorrents.net/torrent/8CE081FF6E4719A68D0376A8EE3AA7C4F4BB00AF.torrent", rows[0]["torrent_url"])


class X1337Tests(unittest.TestCase):
    def test_cloudflare_primary_falls_back_to_mirror_and_keeps_result_after_row_12(self):
        wanted = "The Jimi Hendrix Experience - Electric Ladyland (50th Anniversary Deluxe Edition) (2018) [3CD] FLAC"
        rows = []
        titles = [
            "The Electric State 2025 1080p WEB-DL FLAC",
            "Jimi Hendrix - Are You Experienced FLAC",
        ] + [f"Jimi Hendrix unrelated release {index} FLAC" for index in range(3, 15)]
        titles.append(wanted)
        for index, title in enumerate(titles, start=1):
            rows.append(
                f'<tr><td><a href="/torrent/{index}/release-{index}/">{title}</a></td>'
                f'<td class="coll-2 seeds">{1200 if index == 1 else 800 if index == 2 else 114 if title == wanted else 2}</td>'
                f'<td class="coll-3 leeches">{20 if title == wanted else 1}</td>'
                '<td class="coll-4 size">1.2 GB</td></tr>'
            )
        listing = "<table>" + "".join(rows) + "</table>"

        requested = []
        def fake_http(url, **_kwargs):
            requested.append(url)
            if "1337x.st" in url:
                raise HTTPError(url, 403, "Cloudflare challenge", {}, None)
            if "/search/" in url:
                return listing
            return 'href="magnet:?xt=urn:btih:' + f"{int(url.split('/torrent/')[1].split('/')[0]):040X}" + '"'

        with patch.object(torrent_sources, "_http", side_effect=fake_http):
            results = torrent_sources.search_1337x(
                "Jimi Hendrix Electric Ladyland FLAC", timeout=1,
                artist="Jimi Hendrix", album="Electric Ladyland",
                desktop_compact=True,
            )

        match = next(row for row in results if row["title"] == wanted)
        self.assertEqual((match["seeders"], match["leechers"]), (114, 20))
        self.assertTrue(match["magnet"].startswith("magnet:?xt=urn:btih:"))
        self.assertEqual(match["source"], "1337x")
        detail_requests = [url for url in requested if "/torrent/" in url]
        self.assertEqual(len(detail_requests), 1)
        self.assertIn("/torrent/15/", detail_requests[0])
        search_requests = [url for url in requested if "/search/" in url]
        self.assertEqual(len(search_requests), 1)  # one query on the accessible .la mirror
        self.assertIn("/search/Jimi%20Hendrix/1/", search_requests[0])

    def test_android_default_keeps_album_first_search_sequence(self):
        listing = (
            '<tr><td><a href="/torrent/1/release/">Jimi Hendrix - Electric Ladyland FLAC</a></td>'
            '<td class="coll-2 seeds">10</td><td class="coll-3 leeches">2</td>'
            '<td class="coll-4 size">1 GB</td></tr>'
        )
        requested = []

        def fake_http(url, **_kwargs):
            requested.append(url)
            if "/search/" in url:
                return listing
            return 'href="magnet:?xt=urn:btih:' + "1" * 40 + '"'

        with patch.object(torrent_sources, "_http", side_effect=fake_http):
            torrent_sources.search_1337x(
                "Jimi Hendrix Electric Ladyland FLAC", timeout=1,
                artist="Jimi Hendrix", album="Electric Ladyland",
            )

        first_search = next(url for url in requested if "/search/" in url)
        self.assertIn("/search/Electric%20Ladyland/1/", first_search)


class TorLockTests(unittest.TestCase):
    FEED = '''<?xml version="1.0"?>
    <rss version="2.0" xmlns:torznab="http://torznab.com/schemas/2015/feed"><channel>
      <item><title>Example &amp; Release</title><size>12345</size>
        <link>magnet:?xt=urn:btih:1111111111111111111111111111111111111111&amp;dn=Example</link>
        <torznab:attr name="category" value="3000"/>
        <torznab:attr name="seeders" value="10"/>
        <torznab:attr name="peers" value="15"/>
        <torznab:attr name="leechers" value="5"/>
      </item>
    </channel></rss>'''

    def setUp(self):
        torrent_sources._torlock_feeds.clear()

    def tearDown(self):
        torrent_sources._torlock_feeds.clear()

    def test_official_feed_parses_results_without_detail_requests(self):
        with patch.object(torrent_sources, "_http", return_value=self.FEED) as http, \
                patch.object(torrent_sources, "search_knaben") as fallback:
            rows = torrent_sources.search_torlock("Example & Release", timeout=2)
        self.assertEqual(http.call_count, 1)
        url = urlsplit(http.call_args.args[0])
        self.assertEqual(url.netloc, "www.torlock.com")
        self.assertEqual(url.path, "/torznab/api")
        self.assertEqual(parse_qs(url.query), {
            "t": ["music-search"], "q": ["Example & Release"], "cat": ["3000"], "limit": ["50"],
        })
        self.assertEqual(rows[0]["title"], "Example & Release")
        self.assertEqual(rows[0]["source"], "torlock")
        self.assertNotIn("fallback_for", rows[0])
        self.assertEqual((rows[0]["seeders"], rows[0]["leechers"], rows[0]["size"]), (10, 5, "12345"))
        self.assertEqual(rows[0]["category"], "audio")
        fallback.assert_not_called()

    def test_feed_preserves_zero_leechers_and_can_use_infohash(self):
        feed = self.FEED.replace('<link>', '<comments>').replace('</link>', '</comments>')
        feed = feed.replace('name="leechers" value="5"', 'name="leechers" value="0"')
        feed = feed.replace('</item>', '<torznab:attr name="infohash" value="' + '2' * 40 + '"/></item>')
        rows = torrent_sources._torlock_parse_feed(feed)
        self.assertEqual(rows[0]["leechers"], 0)
        self.assertIn('2' * 40, rows[0]["magnet"])

    def test_feed_derives_leechers_from_total_peers(self):
        rows = torrent_sources._torlock_parse_feed(self.FEED.replace(
            '<torznab:attr name="leechers" value="5"/>', '',
        ))
        self.assertEqual(rows[0]["leechers"], 5)

    def test_valid_empty_feed_does_not_substitute_another_provider(self):
        with patch.object(torrent_sources, "_http", return_value='<rss><channel/></rss>'), \
                patch.object(torrent_sources, "search_knaben") as fallback:
            self.assertEqual(torrent_sources.search_torlock("Example"), [])
        fallback.assert_not_called()

    def test_malformed_feed_uses_explicit_fallback(self):
        for index, feed in enumerate(('<html>Challenge</html>', '<error code="100"/>', '<rss>')):
            with self.subTest(feed=feed):
                with patch.object(torrent_sources, "_http", return_value=feed), \
                        patch.object(torrent_sources, "search_knaben", return_value=[{"source": "knaben:example"}]):
                    rows = torrent_sources.search_torlock(f"Example {index}")
                self.assertEqual(rows[0]["fallback_for"], "torlock")
                self.assertEqual(rows[0]["source"], "knaben:example")

    def test_identical_api_requests_cached_for_one_minute(self):
        with patch.object(torrent_sources.time, "monotonic", return_value=100) as clock, \
                patch.object(torrent_sources, "_http", return_value=self.FEED) as http:
            first = torrent_sources.search_torlock("Example")
            clock.return_value = 130
            second = torrent_sources.search_torlock("Example")
            self.assertEqual(first, second)
            self.assertEqual(http.call_count, 1)
            clock.return_value = 161
            self.assertEqual(torrent_sources.search_torlock("Example"), first)
            self.assertEqual(http.call_count, 2)

    def test_torlock_listing_parser_reads_direct_magnets(self):
        page = """
        <table>
          <tr>
            <td><a href="/torrent/123/example.html">Example Artist - Example Album FLAC</a></td>
            <td>98.5 MB</td><td>21</td><td>4</td>
            <td><a href="magnet:?xt=urn:btih:1111111111111111111111111111111111111111&dn=Example+Artist">Magnet</a></td>
          </tr>
        </table>
        """

        rows = torrent_sources._torlock_parse_listing(page)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Example Artist - Example Album FLAC")
        self.assertEqual(rows[0]["size"], "98.5 MB")
        self.assertEqual(rows[0]["source"], "torlock")
        self.assertEqual(rows[0]["category"], "audio")
        self.assertIn("1111111111111111111111111111111111111111", rows[0]["magnet"])

    def test_torlock_detail_parser_uses_current_mirror(self):
        page = """
        <a href="/torrent/123/example.html">Example Artist - Example Album FLAC</a>
        """

        rows = torrent_sources._torlock_parse_detail_links(page, "https://www.torlock.top")

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["detail_url"], "https://www.torlock.top/torrent/123/example.html")


if __name__ == "__main__":
    unittest.main()
