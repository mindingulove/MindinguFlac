"""Additional torrent search sources beyond torrfetch (piratebay/yts).

torrfetch only ships The Pirate Bay (mirror scraping) and YTS (movies only),
which leaves obscure music albums with almost no coverage. These sources add:
  - apibay:  The Pirate Bay's official JSON API (more reliable than scraping).
  - knaben:  an aggregator that searches many indexers at once.

Each function returns dicts in the same shape torrfetch produces, so results
can be merged directly into the discovery pipeline:
    {title, magnet, size, seeders, leechers, source}
All failures are swallowed and return [] so a dead source never breaks search.
"""
from __future__ import annotations

import json
import html
import logging
import re
import urllib.parse
import urllib.error
import urllib.request
import ssl
import time
import threading
import xml.etree.ElementTree as ET
from collections import OrderedDict
from contextvars import ContextVar, copy_context
from queue import Empty, SimpleQueue
from concurrent.futures import Future, ThreadPoolExecutor, as_completed

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.demonii.com:1337/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://open.stealth.si:80/announce",
]

_DEAD_HASH = "0" * 40
_LIMETORRENTS_BASES = [
    "https://www.limetorrents.fun",
    "https://www.limetorrents.info",
    "https://www.limetorrents.pro",
    "https://www.limetorrents.asia",
    "https://www.limetorrents.zone",
    "https://www.limetorrents.co",
    "https://www.limetorrent.ws",
]
_TORLOCK_BASES = [
    "https://www.torlock.com",
]


def _magnet(info_hash: str, name: str) -> str:
    trackers = "".join(f"&tr={urllib.parse.quote(t)}" for t in _TRACKERS)
    return f"magnet:?xt=urn:btih:{info_hash}&dn={urllib.parse.quote(name or '')}{trackers}"


_request_failures = ContextVar("torrent_request_failures", default=None)
_http_cooldowns = OrderedDict()
_http_cooldown_lock = threading.Lock()
_HTTP_COOLDOWN_SECONDS = {403: 60.0, 404: 300.0, 429: 120.0}
_torlock_feeds = OrderedDict()
_torlock_feed_lock = threading.Lock()


def search_with_diagnostics(search):
    failures = SimpleQueue()
    token = _request_failures.set(failures)
    try:
        rows = search()
    finally:
        _request_failures.reset(token)
    observed = []
    while True:
        try:
            observed.append(failures.get_nowait())
        except Empty:
            return rows, observed


def _http(url: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 12) -> str:
    hdrs = {"User-Agent": "Mozilla/5.0"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    origin = urllib.parse.urlsplit(url)
    host_key = (origin.scheme, origin.netloc)
    url_key = (url,)
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        context = None
    try:
        with _http_cooldown_lock:
            now = time.monotonic()
            for key in (host_key, url_key):
                cached = _http_cooldowns.get(key)
                if cached is None:
                    continue
                until, status = cached
                if now < until:
                    raise urllib.error.HTTPError(url, status, "Provider cooldown", {}, None)
                del _http_cooldowns[key]
        with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
            return resp.read().decode("utf-8", "replace")
    except OSError as exc:
        if (isinstance(exc, urllib.error.HTTPError)
                and exc.code in _HTTP_COOLDOWN_SECONDS
                and exc.reason != "Provider cooldown"):
            # Denials affect the whole origin; a missing URL must not disable
            # other queries on an otherwise healthy provider.
            key = url_key if exc.code == 404 else host_key
            with _http_cooldown_lock:
                _http_cooldowns[key] = (time.monotonic() + _HTTP_COOLDOWN_SECONDS[exc.code], exc.code)
                _http_cooldowns.move_to_end(key)
                while len(_http_cooldowns) > 128:
                    _http_cooldowns.popitem(last=False)
        failures = _request_failures.get()
        if failures is not None:
            reason = getattr(exc, "reason", exc)
            label = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(reason).__name__
            failures.put(f"{urllib.parse.urlsplit(url).hostname} {label}")
        raise


def _dash_search_slug(query: str) -> str:
    slug = re.sub(r"[\s_]+", "-", (query or "").strip())
    slug = re.sub(r"-+", "-", slug).strip("-")
    return urllib.parse.quote(slug, safe="")


def _clean_html_text(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).replace("\xa0", " ").strip()


def _int_from_text(value: str) -> int:
    try:
        return int(re.sub(r"[^\d]", "", value or "") or 0)
    except Exception:
        return 0


def _limetorrents_parse_listing(page: str, limit: int = 30) -> list[dict]:
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", page or "", flags=re.I | re.S)
    parsed: list[dict] = []
    seen_hashes: set[str] = set()
    for row in rows:
        hash_match = re.search(r"itorrents\.net/torrent/([A-Fa-f0-9]{40})\.torrent", row, flags=re.I)
        torrent_url_match = re.search(r'href="(https?://itorrents\.net/torrent/[A-Fa-f0-9]{40}\.torrent[^"]*)"', row, flags=re.I)
        title_match = re.search(
            r'<a\s+href="[^"]*-torrent-\d+\.html"[^>]*>(.*?)</a>',
            row,
            flags=re.I | re.S,
        )
        if not hash_match or not title_match:
            continue
        info_hash = hash_match.group(1).upper()
        if info_hash in seen_hashes:
            continue
        seen_hashes.add(info_hash)
        title = _clean_html_text(title_match.group(1))
        if not title:
            continue

        td_values = [_clean_html_text(value) for value in re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.I | re.S)]
        size = ""
        if len(td_values) >= 3:
            size = td_values[-3]
        seed_match = re.search(r'<td\b[^>]*class="tdseed"[^>]*>(.*?)</td>', row, flags=re.I | re.S)
        leech_match = re.search(r'<td\b[^>]*class="tdleech"[^>]*>(.*?)</td>', row, flags=re.I | re.S)
        parsed.append({
            "title": title,
            "magnet": _magnet(info_hash, title),
            "torrent_url": html.unescape(torrent_url_match.group(1)) if torrent_url_match else "",
            "size": size,
            "seeders": _int_from_text(seed_match.group(1) if seed_match else ""),
            "leechers": _int_from_text(leech_match.group(1) if leech_match else ""),
            "source": "limetorrents",
            "category": "audio",
        })
        if len(parsed) >= limit:
            break
    return parsed


def search_limetorrents(query: str, timeout: int = 12) -> list[dict]:
    """Search LimeTorrents music category."""
    slug = _dash_search_slug(query)
    if not slug:
        return []
    per_mirror_timeout = max(1.0, min(float(timeout), 3.0))

    def fetch_base(base: str) -> list[dict]:
        try:
            return _limetorrents_parse_listing(_http(f"{base}/search/music/{slug}/", timeout=per_mirror_timeout))
        except Exception:
            return []

    executor = ThreadPoolExecutor(max_workers=min(4, len(_LIMETORRENTS_BASES)))
    try:
        futures = [executor.submit(copy_context().run, fetch_base, base) for base in _LIMETORRENTS_BASES]
        for future in as_completed(futures, timeout=per_mirror_timeout + 1.0):
            try:
                results = future.result()
            except Exception:
                continue
            if results:
                executor.shutdown(wait=False, cancel_futures=True)
                return results
    except Exception:
        pass
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return []


def _torlock_parse_listing(page: str, limit: int = 30) -> list[dict]:
    parsed: list[dict] = []
    seen: set[str] = set()
    for magnet_match in re.finditer(r'href=["\'](magnet:\?xt=urn:btih:([^&"\']+)[^"\']*)["\']', page or "", flags=re.I):
        magnet = html.unescape(magnet_match.group(1))
        info_hash = magnet_match.group(2).upper()
        if info_hash in seen:
            continue
        seen.add(info_hash)
        row_start = max(0, (page or "").rfind("<tr", 0, magnet_match.start()))
        row_end = (page or "").find("</tr>", magnet_match.end())
        row = (page or "")[row_start:row_end] if row_start >= 0 and row_end >= 0 else (page or "")[magnet_match.start():magnet_match.end()]
        titles = [_clean_html_text(value) for value in re.findall(r"<a\b[^>]*>(.*?)</a>", row, flags=re.I | re.S)]
        title = next((value for value in titles if value and not value.lower().startswith(("download", "magnet"))), "")
        if not title:
            dn = re.search(r"[?&]dn=([^&]+)", magnet)
            title = urllib.parse.unquote(dn.group(1)) if dn else info_hash
        td_values = [_clean_html_text(value) for value in re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.I | re.S)]
        size = next((value for value in td_values if re.search(r"\b(?:kb|mb|gb|tb)\b", value, flags=re.I)), "")
        numbers = [_int_from_text(value) for value in td_values if _int_from_text(value)]
        parsed.append({
            "title": title,
            "magnet": magnet,
            "size": size,
            "seeders": numbers[-2] if len(numbers) >= 2 else 0,
            "leechers": numbers[-1] if numbers else 0,
            "source": "torlock",
            "category": "audio",
        })
        if len(parsed) >= limit:
            break
    return parsed


def _torlock_detail_magnet(detail_url: str, title: str, timeout: int = 12) -> str:
    try:
        page = _http(detail_url, timeout=timeout)
    except Exception:
        return ""
    magnet_match = re.search(r'href=["\'](magnet:\?xt=urn:btih:[^"\']+)["\']', page, flags=re.I)
    if magnet_match:
        return html.unescape(magnet_match.group(1))
    hash_match = re.search(r"\b([A-Fa-f0-9]{40})\b", page)
    if hash_match:
        return _magnet(hash_match.group(1), title)
    return ""


def _torlock_parse_detail_links(page: str, base: str, limit: int = 12) -> list[dict]:
    candidates: list[dict] = []
    seen_urls: set[str] = set()
    for link_match in re.finditer(r'<a\s+href=["\'](?P<href>/torrent/[^"\']+)["\'][^>]*>(?P<title>.*?)</a>', page or "", flags=re.I | re.S):
        href = link_match.group("href")
        title = _clean_html_text(link_match.group("title"))
        if not href or not title:
            continue
        detail_url = urllib.parse.urljoin(base, href)
        if detail_url in seen_urls:
            continue
        seen_urls.add(detail_url)
        candidates.append({
            "title": title,
            "detail_url": detail_url,
            "size": "",
            "seeders": 0,
            "leechers": 0,
            "source": "torlock",
            "category": "audio",
        })
        if len(candidates) >= limit:
            break
    return candidates


def _torlock_parse_feed(feed: str) -> list[dict]:
    """Read the official Torznab feed without visiting blocked HTML pages."""
    root = ET.fromstring(feed)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("TorLock did not return a Torznab RSS feed")
    out: list[dict] = []
    seen: set[str] = set()
    for item in root.findall("./channel/item"):
        attrs = {
            attr.get("name"): attr.get("value", "")
            for attr in item.findall("{http://torznab.com/schemas/2015/feed}attr")
        }
        title = (item.findtext("title") or "").strip()
        enclosure = item.find("enclosure")
        candidates = (
            attrs.get("magneturl", ""), item.findtext("link") or "",
            enclosure.get("url", "") if enclosure is not None else "",
        )
        magnet = next((value for value in candidates if value.startswith("magnet:?xt=urn:btih:")), "")
        info_hash = attrs.get("infohash", "")
        if not magnet and re.fullmatch(r"[a-fA-F0-9]{40}", info_hash):
            magnet = _magnet(info_hash, title)
        if not title or not magnet or magnet in seen:
            continue
        seen.add(magnet)
        seeders = _int_from_text(attrs.get("seeders", ""))
        leechers = (_int_from_text(attrs["leechers"]) if "leechers" in attrs else
                    max(0, _int_from_text(attrs.get("peers", "")) - seeders))
        category_id = str(attrs.get("category") or item.findtext("category") or "")
        category = ("audio" if category_id.startswith("3") else
                    "video" if category_id.startswith(("2", "5")) else "unknown")
        out.append({
            "title": title, "magnet": magnet,
            "size": str(attrs.get("size") or item.findtext("size") or
                        (enclosure.get("length", "") if enclosure is not None else "")),
            "seeders": seeders, "leechers": leechers,
            "source": "torlock", "category": category,
        })
    return out


def _torlock_api_feed(url: str, timeout: int) -> str:
    # TorLock asks clients to cache identical feed URLs for at least a minute.
    # Share in-flight requests as well: desktop/Android search fans out threads.
    with _torlock_feed_lock:
        cached = _torlock_feeds.get(url)
        owner = cached is None or time.monotonic() >= cached[0]
        if owner:
            pending = Future()
            _torlock_feeds[url] = (time.monotonic() + 60.0, pending)
            _torlock_feeds.move_to_end(url)
            while len(_torlock_feeds) > 128:
                _torlock_feeds.popitem(last=False)
        else:
            pending = cached[1]
    if owner:
        try:
            pending.set_result(_http(url, timeout=timeout, headers={
                "Accept": "application/rss+xml, application/xml, text/xml",
            }))
        except Exception as exc:
            pending.set_exception(exc)
    return pending.result(timeout=timeout)


def search_torlock(query: str, timeout: int = 12) -> list[dict]:
    """Search the official keyless TorLock API's music category."""
    if not query.strip():
        return []
    params = urllib.parse.urlencode({
        "t": "music-search", "q": query.strip(), "cat": "3000", "limit": 50,
    })
    url = f"{_TORLOCK_BASES[0]}/torznab/api?{params}"
    try:
        return _torlock_parse_feed(_torlock_api_feed(url, timeout))
    except Exception:
        return _knaben_fallback(query, timeout, "torlock")


def search_apibay(query: str, timeout: int = 12) -> list[dict]:
    out: list[dict] = []
    try:
        url = "https://apibay.org/q.php?" + urllib.parse.urlencode({"q": query, "cat": 0})
        data = json.loads(_http(url, timeout=timeout))
        for item in data:
            info_hash = (item.get("info_hash") or "").strip()
            name = item.get("name")
            if not name or not info_hash or info_hash == _DEAD_HASH:
                continue
            
            # Map TPB categories to generic ones
            cat_id = str(item.get("category") or "0")
            category = "unknown"
            if cat_id.startswith("1"): # Audio
                category = "audio"
            elif cat_id.startswith("2"): # Video
                category = "video"
            
            out.append({
                "title": name,
                "magnet": _magnet(info_hash, name),
                "size": str(item.get("size") or ""),
                "seeders": int(item.get("seeders") or 0),
                "leechers": int(item.get("leechers") or 0),
                "source": "apibay",
                "category": category,
            })
    except Exception:
        pass
    return out


def search_knaben(query: str, timeout: int = 12) -> list[dict]:
    out: list[dict] = []
    if not query.strip():
        return out
    try:
        # Use the canonical host and GET API. Redirecting a POST from .eu can
        # discard its body and return recent uploads instead of search hits.
        params = urllib.parse.urlencode({
            "q": query.strip(), "o": "seeders", "d": "desc", "s": 50,
        })
        data = json.loads(_http(
            "https://api.knaben.org/v2/search?" + params,
            timeout=timeout,
        ))
        for item in (data.get("hits") or []):
            title = item.get("title")
            magnet = item.get("magnetUrl")
            info_hash = item.get("hash")
            if not magnet and info_hash:
                magnet = _magnet(info_hash, title or "")
            if not title or not magnet:
                continue
            
            cat = str(item.get("category") or "unknown").lower()
            category = "unknown"
            if "audio" in cat or "music" in cat:
                category = "audio"
            elif "video" in cat or "movie" in cat or "show" in cat:
                category = "video"

            out.append({
                "title": title,
                "magnet": magnet,
                "size": str(item.get("bytes") or ""),
                "seeders": int(item.get("seeders") or 0),
                "leechers": int(item.get("peers") or 0),
                "source": "knaben:" + str(item.get("tracker") or item.get("cachedOrigin") or "agg"),
                "category": category,
            })
    except Exception:
        pass
    return out


def _knaben_fallback(query: str, timeout: int, provider: str) -> list[dict]:
    """Keep fallback provenance visible instead of claiming direct-provider hits."""
    rows = search_knaben(query, timeout)
    for row in rows:
        row["fallback_for"] = provider
    return rows


def _1337x_parse_listing(page: str, base: str, limit: int = 100) -> list[dict]:
    results = []
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", page, flags=re.I | re.S):
        match = re.search(
            r"<a[^>]+href=[\"'](?P<href>/torrent/\d+/[^\"']+)[\"'][^>]*>(?P<title>.*?)</a>",
            row, flags=re.I | re.S,
        )
        if not match:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", match.group("title"))).strip()
        if not title:
            continue
        cells = {}
        for cls, content in re.findall(
            r"<td[^>]+class=[\"'](?P<class>[^\"']+)[\"'][^>]*>(?P<content>.*?)</td>",
            row, flags=re.I | re.S,
        ):
            cells[cls] = html.unescape(re.sub(r"<[^>]+>", "", content)).strip()
        try:
            seeders = int(re.sub(r"[^\d]", "", cells.get("coll-2 seeds", "")) or 0)
        except Exception:
            seeders = 0
        try:
            leechers = int(re.sub(r"[^\d]", "", cells.get("coll-3 leeches", "")) or 0)
        except Exception:
            leechers = 0
        results.append({
            "title": title,
            "detail_url": urllib.parse.urljoin(base, match.group("href")),
            "size": cells.get("coll-4 size", ""),
            "seeders": seeders,
            "leechers": leechers,
            "source": "1337x",
            "category": "audio",
        })
        if len(results) >= limit:
            break
    return results


def _1337x_detail_magnet(detail_url: str, title: str, timeout: int) -> str:
    try:
        page = _http(detail_url, timeout=timeout)
    except Exception:
        return ""
    match = re.search(r"href=[\"'](magnet:\?xt=urn:btih:[^\"']+)[\"']", page, flags=re.I)
    if match:
        return html.unescape(match.group(1))
    # Some mirrors expose the info hash separately from the magnet action.
    match = re.search(r"magnet:\?xt=urn:btih:([a-f0-9]{40})", page, flags=re.I)
    return _magnet(match.group(1), title) if match else ""


def search_1337x(
    query: str,
    timeout: int = 12,
    artist: str = "",
    album: str = "",
    desktop_compact: bool = False,
) -> list[dict]:
    """Search 1337x with accessible mirrors and a Knaben fallback.

    The .la mirror is tried before the challenged .st host and older .to host.
    Searching the artist alone prevents broad multiword queries from hiding a good
    album past the first few rows; the unified fuzzy/swarm ranker decides which
    of those rows belong in the candidate list.
    """
    if desktop_compact:
        # Desktop already fans track, album, and lossless queries across the
        # trackers. Search 1337x by artist first: its album-only index can bury
        # the matching record under unrelated high-seed "Electric" results.
        # Keep the supplied query as one fallback without tripling each call.
        queries = list(dict.fromkeys(
            value.strip() for value in (artist, query) if value and value.strip()
        ))
    else:
        # Keep Android and other callers on their existing provider query path.
        queries = list(dict.fromkeys(
            value.strip() for value in (album, query, artist) if value and value.strip()
        ))
    cloudflare_challenge = False
    collected: list[dict] = []
    seen_details: set[str] = set()
    for search_query in queries:
        slug = urllib.parse.quote(search_query, safe="")
        # .st is currently challenged for direct clients, while .la serves the
        # same index. Try the working mirror first to avoid spending the short
        # Android request timeout on a Cloudflare response.
        for base in ("https://1337x.la", "https://1337x.st", "https://1337x.to"):
            try:
                page = _http(f"{base}/search/{slug}/1/", timeout=timeout)
                candidates = _1337x_parse_listing(page, base, limit=100)
            except Exception as exc:
                if "403" in str(exc) or "cloudflare" in str(exc).lower() or "challenge" in str(exc).lower():
                    cloudflare_challenge = True
                candidates = []
            candidates = [row for row in candidates if row["detail_url"] not in seen_details]
            if desktop_compact:
                # Resolve relevant rows before applying the detail-request cap;
                # this prevents unrelated high-seed matches from using up the
                # desktop request budget.
                artist_tokens = {
                    token for token in re.findall(r"[a-z0-9]+", artist.lower())
                    if len(token) >= 2 and token not in {"the", "and", "feat", "with"}
                }
                album_tokens = {
                    token for token in re.findall(r"[a-z0-9]+", album.lower())
                    if len(token) >= 3 and token not in {"the", "and", "feat", "with", "edition", "deluxe", "flac", "lossless"}
                }
                query_tokens = {
                    token for token in re.findall(r"[a-z0-9]+", query.lower())
                    if len(token) >= 3 and token not in {
                        "the", "and", "feat", "with", "flac", "lossless", "audio",
                        "music", "mp3", "320", "320kbps", "24bit", "16bit",
                    }
                }
                content_tokens = query_tokens - artist_tokens

                def is_relevant_listing_row(row: dict) -> bool:
                    title_tokens = set(re.findall(r"[a-z0-9]+", row["title"].lower()))
                    if artist_tokens and len(artist_tokens & title_tokens) < min(2, len(artist_tokens)):
                        return False
                    expected = album_tokens or content_tokens
                    return not expected or bool(expected & title_tokens)

                candidates = [row for row in candidates if is_relevant_listing_row(row)]
            # Keep the existing seed-based detail cap for Android; desktop
            # filters relevance first, then ranks the merged magnet candidates.
            candidates.sort(key=lambda row: int(row.get("seeders") or 0), reverse=True)
            candidates = candidates[:30 if desktop_compact else 50]
            if not candidates:
                continue
            seen_details.update(row["detail_url"] for row in candidates)
            out = []
            with ThreadPoolExecutor(max_workers=min(12, len(candidates))) as executor:
                futures = [executor.submit(copy_context().run, _1337x_detail_magnet, item["detail_url"], item["title"], timeout) for item in candidates]
                for item, future in zip(candidates, futures):
                    try:
                        magnet = future.result() or ""
                    except Exception:
                        magnet = ""
                    if magnet:
                        result = dict(item)
                        result["magnet"] = magnet
                        result.pop("detail_url", None)
                        out.append(result)
            collected.extend(out)
            # The first reachable mirror provides the same index. Avoid
            # repeating each query against mirrors after it returned rows.
            if out:
                break
        if desktop_compact and collected:
            break
    if collected:
        return collected
    fallback = _knaben_fallback(query, timeout, "1337x")
    if cloudflare_challenge:
        if fallback:
            logging.getLogger(__name__).warning(
                "1337x blocked this automated request with a Cloudflare challenge; "
                "using %d Knaben fallback candidate(s)", len(fallback),
            )
        else:
            logging.getLogger(__name__).warning(
                "1337x blocked this automated request with a Cloudflare challenge, "
                "and the Knaben fallback returned no candidates",
            )
    return fallback


def search_kickass(query: str, timeout: int = 12) -> list[dict]:
    """Compatibility option backed by Knaben; no live direct Kickass API."""
    return _knaben_fallback(query, timeout, "kickass")


def search_extra(query: str, timeout: int = 12) -> list[dict]:
    """Query all extra sources in parallel and return the merged results."""
    results: list[dict] = []
    # Reordered to prioritize 1337x and Kickass results in the execution pool
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(search_1337x, query, timeout),
            executor.submit(search_kickass, query, timeout),
            executor.submit(search_knaben, query, timeout),
            executor.submit(search_apibay, query, timeout),
        ]
        for future in futures:
            try:
                results += future.result() or []
            except Exception:
                pass
    return results


# ── Music video clip search ──────────────────────────────────────────────────

_VIDEO_CLIP_EXTS = frozenset((".mp4", ".mkv", ".avi", ".webm", ".mov", ".m4v"))
_VIDEO_CLIP_MAX_BYTES = 2 * 1024 ** 3  # 2 GB; full concerts are usually larger


def _looks_like_clip(title: str) -> bool:
    """True when the torrent name suggests a music video clip rather than a full concert/album."""
    low = (title or "").lower()
    if any(w in low for w in ("concert", "live at", "full album", "discography", "dvdrip", "blu-ray", "bluray", "bdrip")):
        return False
    if any(w in low for w in ("music video", "official video", "official clip", "video clip", "mv ", " mv", "promo")):
        return True
    return True  # accept by default; size filter handles the rest


def _search_apibay_music_video(query: str, timeout: int) -> list[dict]:
    """Apibay search restricted to TPB category 200 (Video) which includes 203 Music Videos."""
    out: list[dict] = []
    try:
        # cat=200 = All Video; cat=203 = Music Videos specifically
        for cat in ("203", "200"):
            url = "https://apibay.org/q.php?" + urllib.parse.urlencode({"q": query, "cat": cat})
            data = json.loads(_http(url, timeout=timeout))
            for item in data:
                info_hash = (item.get("info_hash") or "").strip()
                name = item.get("name")
                if not name or not info_hash or info_hash == _DEAD_HASH:
                    continue
                out.append({
                    "title": name,
                    "magnet": _magnet(info_hash, name),
                    "size": str(item.get("size") or ""),
                    "seeders": int(item.get("seeders") or 0),
                    "leechers": int(item.get("leechers") or 0),
                    "source": f"apibay_video:{cat}",
                    "category": "video",
                })
            if out:
                break
    except Exception:
        pass
    return out


def _search_knaben_music_video(query: str, timeout: int) -> list[dict]:
    out: list[dict] = []
    try:
        body = json.dumps({
            "query": query,
            "order_by": "seeders",
            "order_direction": "desc",
            "size": 30,
            "hide_unsafe": False,
            "categories": ["Video"],
        }).encode()
        data = json.loads(_http(
            "https://api.knaben.eu/v1",
            data=body,
            headers={"Content-Type": "application/json"},
            timeout=timeout,
        ))
        for item in (data.get("hits") or []):
            title = item.get("title")
            magnet = item.get("magnetUrl")
            info_hash = item.get("hash")
            if not magnet and info_hash:
                magnet = _magnet(info_hash, title or "")
            if not title or not magnet:
                continue
            out.append({
                "title": title,
                "magnet": magnet,
                "size": str(item.get("bytes") or ""),
                "seeders": int(item.get("seeders") or 0),
                "leechers": int(item.get("peers") or 0),
                "source": "knaben_video:" + str(item.get("tracker") or "agg"),
                "category": "video",
            })
    except Exception:
        pass
    return out
