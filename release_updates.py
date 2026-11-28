"""Check the latest public Mindinguflac release without installing anything."""
from __future__ import annotations

import re
from urllib.parse import urlparse

import requests
from packaging.version import InvalidVersion, Version

APP_VERSION = "1.4.4"
API_URL = "https://api.github.com/repos/mindingulove/MindinguFlac/releases/latest"
RELEASE_PREFIX = "/mindingulove/MindinguFlac/releases/tag/"


def valid_release_url(url: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.netloc.lower() == "github.com"
            and not parsed.query and not parsed.fragment
            and re.fullmatch(r"v?\d+\.\d+\.\d+", parsed.path.removeprefix(RELEASE_PREFIX)) is not None
            and parsed.path.startswith(RELEASE_PREFIX))


def check_release(session=requests) -> dict:
    response = session.get(API_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": f"Mindinguflac/{APP_VERSION}"}, timeout=8)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return {"available": False, "current": APP_VERSION}
    tag = str(data.get("tag_name") or "")
    url = str(data.get("html_url") or "")
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", tag) or not valid_release_url(url) or url.rsplit("/", 1)[-1] != tag:
        return {"available": False, "current": APP_VERSION}
    try:
        available = Version(tag) > Version(APP_VERSION)
    except InvalidVersion:
        available = False
    return {"available": available, "current": APP_VERSION, "version": tag.lstrip("v"), "url": url}
