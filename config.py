from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_NAME = "Mindinguflac"


if getattr(sys, "frozen", False):
    os.environ.setdefault("MINDINGUFLAC_DESKTOP", "1")


def is_desktop_mode() -> bool:
    return os.environ.get("MINDINGUFLAC_DESKTOP") == "1"


def _windows_dir(env_name: str, fallback: Path) -> Path:
    value = os.environ.get(env_name)
    return Path(value) if value else fallback


def _environment_path(name: str) -> Path | None:
    """Return an absolute path supplied by a platform host, when present.

    Android embeds the Python runtime inside the APK, so its source directory is
    read-only.  The host activity supplies app-private writable directories via
    these environment variables before importing the backend.
    """
    value = str(os.environ.get(name) or "").strip()
    if not value:
        return None
    try:
        return Path(value).expanduser().absolute()
    except Exception:
        return Path(value)


def app_data_dir() -> Path:
    override = _environment_path("MINDINGUFLAC_DATA_DIR")
    if override is not None:
        return override
    if not is_desktop_mode():
        return ROOT / "data"
    try:
        home = Path.home()
    except Exception:
        return ROOT / "data"
        
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        return _windows_dir("APPDATA", home / "AppData" / "Roaming") / APP_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / APP_NAME


def default_cache_dir() -> Path:
    override = _environment_path("MINDINGUFLAC_CACHE_DIR")
    if override is not None:
        return override
    if not is_desktop_mode():
        return ROOT / "data" / "cache"
    try:
        home = Path.home()
    except Exception:
        return ROOT / "data" / "cache"

    if sys.platform == "darwin":
        return home / "Library" / "Caches" / APP_NAME / "cache"
    if sys.platform == "win32":
        return _windows_dir("LOCALAPPDATA", home / "AppData" / "Local") / APP_NAME / "Cache"
    return Path(os.environ.get("XDG_CACHE_HOME", home / ".cache")) / APP_NAME / "cache"


def default_music_dir() -> Path:
    override = _environment_path("MINDINGUFLAC_MUSIC_DIR")
    if override is not None:
        return override
    if not is_desktop_mode():
        return ROOT / "data" / "music"
    try:
        return Path.home() / "Music" / APP_NAME
    except Exception:
        return ROOT / "data" / "music"


def jobs_path() -> Path:
    return app_data_dir() / "jobs.json"


@dataclass
class MusicIndexerConfig:
    name: str
    type: str = "musicbrainz"
    url: str = ""
    api_key: str = ""
    enabled: bool = True


@dataclass
class AppConfig:
    profile_name: str = ""
    cache_dir: Path = field(default_factory=default_cache_dir)
    music_dir: Path = field(default_factory=default_music_dir)
    default_quality: str = "best"
    download_service: str = "youtube"
    cache_cleanup_frequency: str = "never"
    cache_videos: bool = False
    last_cache_cleanup: float = 0
    strict_title_match: bool = False
    demo_music_indexer: bool = True
    music_indexers: list[MusicIndexerConfig] = field(default_factory=list)
    volume: float = 1.0
    normalize_volume: bool = False
    track_max_retries: int = 1
    download_engine: str = "ytp-dl"
    torrent_playback_candidates: int = 3
    torrent_prefetch_candidates: int = 2
    torrent_metadata_timeout_seconds: int = 60
    duck_model: str = "1"
    ai_provider: str = "duckai"
    gemini_model: str = "flash"
    tour_source: str = "ai"
    tour_city: str = ""
    tour_lat: str = ""
    tour_lon: str = ""
    tour_state: str = ""
    tour_country: str = ""
    discogs_token: str = ""
    preferred_audio_output_id: str = ""
    preferred_audio_output_name: str = ""
    preferred_native_device_uid: str = ""
    preferred_bluetooth_address: str = ""

    def public_dict(self) -> dict:
        def _safe_path(p: Path) -> str:
            try:
                # expanduser() handles ~ while absolute() makes it full path without symlink resolution
                return str(p.expanduser().absolute())
            except Exception:
                return str(p)

        return {
            "profile_name": self.profile_name,
            "cache_dir": _safe_path(self.cache_dir),
            "music_dir": _safe_path(self.music_dir),
            "default_quality": self.default_quality,
            "download_service": self.download_service,
            "download_engine": self.download_engine,
            "torrent_playback_candidates": self.torrent_playback_candidates,
            "torrent_prefetch_candidates": self.torrent_prefetch_candidates,
            "torrent_metadata_timeout_seconds": self.torrent_metadata_timeout_seconds,
            "duck_model": self.duck_model,
            "ai_provider": self.ai_provider,
            "gemini_model": self.gemini_model,
            "tour_source": self.tour_source,
            "tour_city": self.tour_city,
            "tour_lat": self.tour_lat,
            "tour_lon": self.tour_lon,
            "tour_state": self.tour_state,
            "tour_country": self.tour_country,
            "cache_cleanup_frequency": self.cache_cleanup_frequency,
            "cache_videos": self.cache_videos,
            "last_cache_cleanup": self.last_cache_cleanup,
            "strict_title_match": self.strict_title_match,
            "demo_music_indexer": self.demo_music_indexer,
            "music_indexers": [vars(item) for item in self.music_indexers],
            "volume": self.volume,
            "normalize_volume": self.normalize_volume,
            "track_max_retries": self.track_max_retries,
            "discogs_token": self.discogs_token,
            "preferred_audio_output_id": self.preferred_audio_output_id,
            "preferred_audio_output_name": self.preferred_audio_output_name,
            "preferred_native_device_uid": self.preferred_native_device_uid,
            "preferred_bluetooth_address": self.preferred_bluetooth_address,
        }

    @classmethod
    def from_public_dict(cls, value: dict) -> "AppConfig":
        music_indexers = [MusicIndexerConfig(**item) for item in value.get("music_indexers", [])]
        
        cache_dir_str = (value.get("cache_dir") or "").strip()
        music_dir_str = (value.get("music_dir") or "").strip()
        
        def _to_path(s: str, default_fn) -> Path:
            if not s:
                return default_fn().expanduser().absolute()
            try:
                return Path(s).expanduser().absolute()
            except Exception:
                return default_fn().expanduser().absolute()

        rt = value.get("track_max_retries")
        if rt is None:
            rt = 1
        else:
            try: rt = int(rt)
            except: rt = 1

        tour_source = str(value.get("tour_source", "ai") or "ai").strip().lower()
        if tour_source not in {"ai", "hypebot"}:
            tour_source = "ai"

        def candidate_count(name: str, default: int) -> int:
            try:
                return max(1, min(8, int(value.get(name, default))))
            except (ValueError, TypeError, OverflowError):
                return default

        try:
            metadata_timeout = max(10, min(180, int(value.get("torrent_metadata_timeout_seconds", 60))))
        except (ValueError, TypeError, OverflowError):
            metadata_timeout = 60
        if (str(value.get("download_engine", "")).lower() == "torrent"
                and str(value.get("download_service", "")).lower() in {"torrentdownloads", "solidtorrents"}):
            value = {**value, "download_service": "all"}
        return cls(
            profile_name=str(value.get("profile_name", "") or "").strip()[:40],
            cache_dir=_to_path(cache_dir_str, default_cache_dir),
            music_dir=_to_path(music_dir_str, default_music_dir),
            default_quality=value.get("default_quality", "best"),
            download_service=value.get("download_service", cls.download_service),
            cache_cleanup_frequency=str(value.get("cache_cleanup_frequency", "never") or "never"),
            cache_videos=bool(value.get("cache_videos", False)),
            last_cache_cleanup=float(value.get("last_cache_cleanup", 0) or 0),
            strict_title_match=bool(value.get("strict_title_match", False)),
            demo_music_indexer=bool(value.get("demo_music_indexer", True)),
            music_indexers=music_indexers,
            volume=float(value.get("volume", 1.0)),
            normalize_volume=bool(value.get("normalize_volume", False)),
            track_max_retries=rt,
            download_engine=value.get("download_engine", cls.download_engine),
            torrent_playback_candidates=candidate_count("torrent_playback_candidates", 3),
            torrent_prefetch_candidates=candidate_count("torrent_prefetch_candidates", 2),
            torrent_metadata_timeout_seconds=metadata_timeout,
            duck_model=str(value.get("duck_model", "1") or "1"),
            ai_provider=str(value.get("ai_provider", "duckai") or "duckai"),
            gemini_model=str(value.get("gemini_model", "gemini-1.5-flash") or "gemini-1.5-flash"),
            tour_source=tour_source,
            tour_city=str(value.get("tour_city", "") or "").strip(),
            tour_lat=str(value.get("tour_lat", "") or "").strip(),
            tour_lon=str(value.get("tour_lon", "") or "").strip(),
            tour_state=str(value.get("tour_state", "") or "").strip(),
            tour_country=str(value.get("tour_country", "") or "").strip(),
            discogs_token=str(value.get("discogs_token", "") or "").strip(),
            preferred_audio_output_id=str(value.get("preferred_audio_output_id", "") or "").strip(),
            preferred_audio_output_name=str(value.get("preferred_audio_output_name", "") or "").strip(),
            preferred_native_device_uid=str(value.get("preferred_native_device_uid", "") or "").strip(),
            preferred_bluetooth_address=str(value.get("preferred_bluetooth_address", "") or "").strip(),
        )


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        return AppConfig()
    try:
        return AppConfig.from_public_dict(json.loads(path.read_text("utf-8")))
    except Exception:
        return AppConfig()


def save_config(path: Path, config: AppConfig) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config.public_dict(), indent=2), "utf-8")
