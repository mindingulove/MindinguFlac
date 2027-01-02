"""Provider jobs through Mornye's versioned local REST API."""
from __future__ import annotations

import os
import time
from pathlib import Path

from requests.exceptions import Timeout

from mornye_runtime import request, verification_pending, verification_manual


class MornyeRateLimited(RuntimeError):
    """The provider gateway refused this address with 429."""


def rate_limit_remaining() -> float:
    """Seconds the provider gateway still refuses requests (0 when unknown)."""
    if not os.environ.get("MORNYE_EXT_DIR"):
        from mornye_runtime import configure
        configure()
    try:
        from mornye.core.signed_session_mobile import rate_limited_seconds
    except ImportError:
        return 0.0
    return rate_limited_seconds()


def _raise_if_rate_limited() -> None:
    # Every provider goes through the same gateway, so retrying another one
    # only spends more requests; a long wait means the daily quota is gone.
    remaining = rate_limit_remaining()
    if remaining > 60:
        hours, minutes = divmod(int(remaining + 59) // 60, 60)
        wait = f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"
        raise MornyeRateLimited(f"Mornye download limit reached; it resets in about {wait}")


def run(url: str, output_dir: Path, job: dict, manager):
    _raise_if_rate_limited()
    providers = request("GET", "/extensions").get("providers", [])
    installed = [row["provider"] for row in providers if row.get("installed")]
    if not installed:
        raise RuntimeError("Mornye needs an installed provider extension.")
    selected = str(job.get("service") or "").replace("apple_music", "apple")
    # Explicit installed IDs are more robust than assuming upstream ships
    # providers. Put the user's selected service first, then installed peers.
    installed.sort(key=lambda name: (not name.removeprefix("ext:").startswith(selected), name))
    if os.environ.get("MINDINGUFLAC_ANDROID") == "1":
        # Each provider has its own signed session, and a lapsed one needs a
        # Cloudflare check the user must tap. Falling back through every
        # provider would ask for one per provider, so the phone uses only
        # the selected service when it is installed.
        chosen = [name for name in installed if name.removeprefix("ext:").startswith(selected)]
        installed = chosen or installed
        if not job.get("prefetch"):
            # A failed check pauses verification for 5 min, then 15, ...; in
            # the pause the extension only reports "Download API failed" and
            # no challenge is shown. A song the user picked tries again.
            _clear_verification_pause()
    output_dir.mkdir(parents=True, exist_ok=True)
    result = request("POST", "/downloads", payload={
        "url": url, "quality": job.get("quality") or "LOSSLESS",
        "services": installed, "output_dir": str(output_dir.resolve()),
    })
    remote_id = str(result["id"])
    with manager._lock:
        job["mornye_job_id"] = remote_id
    _watch_download(remote_id, job, manager)


def _watch_download(remote_id: str, job: dict, manager) -> None:
    path = f"/downloads/{remote_id}"
    last_progress = time.monotonic()
    last_report = last_progress
    last_phase = ""
    last_bytes = completed = 0
    streaming = job.get("mode", "stream") == "stream"
    verification_start = None

    def cancel():
        # A stalled loopback API must not hold up the playback fallback.
        try:
            request("POST", path + "/cancel", payload={}, timeout=5)
        except Exception:
            manager._append_cache_event(job, "provider", "Mornye did not confirm cancellation")

    while True:
        if job["id"] in manager._cancel_flags:
            cancel()
            return
        try:
            _raise_if_rate_limited()
        except MornyeRateLimited:
            cancel()
            raise
        try:
            result = request("GET", path, timeout=5)
        except Timeout:
            # The embedded server can be busy while a provider opens a check.
            result = {"status": "unresponsive"}
        status = str(result.get("status") or "running").lower()
        if status == "done":
            manager._append_cache_event(job, "provider", "Mornye completed the download")
            return
        if status in {"failed", "cancelled"}:
            error = result.get("error") or f"Mornye download {status}"
            if status == "failed" and _verification_paused():
                error = ("Provider verification did not complete, so the download was refused. "
                         "Play the song again to retry the check.")
            raise RuntimeError(error)

        payload = result.get("payload") or {}
        total = int(payload.get("items") or 0)
        count = int(payload.get("completed_items") or 0)
        now = time.monotonic()
        size = int(job.get("_last_active_bytes") or job.get("downloaded_bytes") or 0)
        if size > last_bytes or count > completed:
            last_bytes, completed = max(size, last_bytes), max(count, completed)
            last_progress = now

        if verification_pending.is_set():
            if verification_start is None:
                verification_start = now
            phase = ("Complete CAPTCHA in verification window" if verification_manual.is_set()
                     else "Waiting for provider verification")
            limit = 180
            idle = now - verification_start
        else:
            if verification_start is not None:
                last_progress, verification_start = now, None
            idle = now - last_progress
            limit = 300 if last_bytes or not streaming else 45
            if status == "queued":
                phase = "Waiting in provider queue"
                if streaming and not last_bytes:
                    limit = 15
            elif status == "unresponsive":
                phase = "Waiting for local service"
            elif status == "paused":
                phase = "Provider paused"
            elif last_bytes:
                phase = "Downloading audio"
            else:
                phase = "Waiting for provider audio"

        if idle >= limit:
            cancel()
            raise RuntimeError(f"Mornye stalled for {int(idle)}s: {phase.lower()}")
        message = f"Mornye: {phase}"
        if idle >= 5:
            message += f" ({int(idle)}s without progress)"
        with manager._lock:
            job["last_status"] = message
            if total:
                job["progress"] = max(float(job.get("progress") or 0), min(95, count / total * 100))
        if phase != last_phase or now - last_report >= 10:
            manager._append_cache_event(job, "provider", message)
            last_phase, last_report = phase, now
        time.sleep(0.5)


def _verification_pauses() -> list[Path]:
    """Mornye's per-gateway pause files after a failed signed-session check."""
    root = os.environ.get("MORNYE_DATA_DIR")
    return list((Path(root) / "signed_sessions").glob(".*.auth-backoff.json")) if root else []


def _clear_verification_pause() -> None:
    for path in _verification_pauses():
        path.unlink(missing_ok=True)


def _verification_paused() -> bool:
    return bool(_verification_pauses())
