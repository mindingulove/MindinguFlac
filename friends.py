"""Local identities and encrypted records for the decentralized friends feature."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from config import app_data_dir

_lock = threading.RLock()
_worker_started = False
_invite_cursor = 0
_wake = threading.Event()
_photo_publications: dict[tuple[str, str], float] = {}
_queue_publications: dict[tuple[str, str, str], float] = {}
_event_callback = None


def set_event_callback(callback) -> None:
    global _event_callback
    _event_callback = callback


def notify_event(kind: str, name: str, friend_id: str = "", message: str = "") -> None:
    callback = _event_callback
    if callback:
        try:
            callback(kind, name, friend_id, message)
        except Exception:
            pass


def _b(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb(value: str, size: int | None = None) -> bytes:
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Invalid friend invitation")
    try:
        result = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except Exception as exc:
        raise ValueError("Invalid friend invitation") from exc
    if size is not None and len(result) != size:
        raise ValueError("Invalid friend invitation")
    return result


def _public(key) -> str:
    return _b(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def _path() -> Path:
    return app_data_dir() / "friends" / "state.json"


def _load() -> dict:
    path = _path()
    if path.exists():
        value = json.loads(path.read_text("utf-8"))
        if not isinstance(value, dict) or value.get("version") != 1:
            raise ValueError("Invalid friends data")
        return value
    try:
        import recovery_secret
        credential = recovery_secret.get_or_create()
        master = _unb(credential["secret"], 32)
        signing_seed = hmac.new(master, b"Mindinguflac friend signing v1", hashlib.sha256).digest()
        exchange_seed = hmac.new(master, b"Mindinguflac friend exchange v1", hashlib.sha256).digest()
        source = credential["store"]
    except Exception:
        # Existing data must always remain usable even if the OS store is locked.
        signing_seed, exchange_seed, source = secrets.token_bytes(32), secrets.token_bytes(32), "local"
    value = {"version": 1, "name": "", "signing_seed": _b(signing_seed),
             "exchange_seed": _b(exchange_seed), "recovery_source": source,
             "share_activity": True, "friends": [], "invites": []}
    _save(value)
    return value


def _save(value: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, separators=(",", ":"))
    os.replace(temp, path)


def _identity(data: dict) -> tuple[str, str]:
    return (_public(Ed25519PrivateKey.from_private_bytes(_unb(data["signing_seed"], 32))),
            _public(X25519PrivateKey.from_private_bytes(_unb(data["exchange_seed"], 32))))


def _record_keys(seed: bytes) -> tuple[str, str]:
    public = _public(Ed25519PrivateKey.from_private_bytes(seed))
    expanded = bytearray(hashlib.sha512(seed).digest())
    expanded[0] &= 248
    expanded[31] &= 63
    expanded[31] |= 64
    return public, _b(expanded)


def _engine():
    if os.environ.get("MINDINGUFLAC_ANDROID") == "1":
        from java import jclass
        return jclass("com.mindinguflac.android.AndroidTorrentEngine")
    from desktop_jlibtorrent import engine_class
    return engine_class()


def _put(seed: bytes, salt: bytes, value: str) -> None:
    public, secret = _record_keys(seed)
    _engine().friendsDhtPut(public, secret, _b(salt), value)


def _get(public: str, salt: bytes, timeout: int = 5) -> str:
    return str(_engine().friendsDhtGet(public, _b(salt), timeout) or "")


def _key(data: dict, peer_exchange: str) -> bytes:
    private = X25519PrivateKey.from_private_bytes(_unb(data["exchange_seed"], 32))
    shared = private.exchange(X25519PublicKey.from_public_bytes(_unb(peer_exchange, 32)))
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"Mindinguflac friends v1").derive(shared)


def _encrypt(data: dict, peer_exchange: str, payload: dict) -> str:
    nonce = secrets.token_bytes(12)
    plain = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    value = _b(nonce + AESGCM(_key(data, peer_exchange)).encrypt(nonce, plain, None))
    if len(value) > 900:
        raise ValueError("Message is too long")
    return value


def _decrypt(data: dict, peer_exchange: str, value: str) -> dict:
    raw = _unb(value)
    if len(raw) < 29:
        raise ValueError("Invalid encrypted record")
    decoded = json.loads(AESGCM(_key(data, peer_exchange)).decrypt(raw[:12], raw[12:], None))
    if not isinstance(decoded, dict):
        raise ValueError("Invalid encrypted record")
    return decoded


def status() -> dict:
    with _lock:
        data = _load()
        public, _ = _identity(data)
        return {"name": data["name"], "id": public, "bio": data.get("bio", ""), "photo": data.get("photo", ""),
                "share_activity": data.get("share_activity", True),
                "friends": [{k: v for k, v in friend.items() if k not in {"exchange_key", "request"}}
                            for friend in data["friends"]],
                "network": data.get("network", "starting"), "sync_warning": data.get("sync_warning", ""),
                "recovery_source": data.get("recovery_source", "local"),
                "jam_host": data.get("jam_host"), "jam_joined": data.get("jam_joined")}


def update_profile(name: str, share_activity: bool, bio: str | None = None, photo: str | None = None) -> dict:
    name = str(name or "").strip()
    if not name or len(name) > 40:
        raise ValueError("Choose a name of up to 40 characters")
    if bio is not None:
        bio = str(bio).strip()
        if len(bio.encode("utf-8")) > 160:
            raise ValueError("Description must be at most 160 bytes")
    if photo is not None and photo:
        if not photo.startswith("data:image/webp;base64,"):
            raise ValueError("Invalid profile photo")
        try:
            image = base64.b64decode(photo.split(",", 1)[1], validate=True)
            if not image.startswith(b"RIFF") or image[8:12] != b"WEBP" or len(image) > 420:
                raise ValueError()
        except Exception as exc:
            raise ValueError("Profile photo is too large or invalid") from exc
    with _lock:
        data = _load()
        data.update(name=name, share_activity=bool(share_activity))
        if bio is not None:
            data["bio"] = bio
        if photo is not None:
            data["photo"] = photo
        data["profile_updated"] = time.time()
        _save(data)
    _wake.set()
    return status()


def sync_name(name: str) -> None:
    name = str(name or "").strip()[:40]
    if not name:
        return
    with _lock:
        data = _load()
        if data.get("name") != name:
            data["name"] = name
            _save(data)


def export_backup(password: str) -> dict:
    if len(password) < 8:
        raise ValueError("Use a backup password of at least 8 characters")
    with _lock:
        plain = json.dumps(_load(), ensure_ascii=False, separators=(",", ":")).encode()
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    key = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return {"format": "mindinguflac-friends-backup-v1", "salt": _b(salt), "nonce": _b(nonce),
            "data": _b(AESGCM(key).encrypt(nonce, plain, b"mindinguflac-friends-backup-v1"))}


def import_backup(backup: dict, password: str) -> dict:
    if not isinstance(backup, dict) or backup.get("format") != "mindinguflac-friends-backup-v1":
        raise ValueError("Invalid friends backup")
    try:
        # Backups include conversation history, so allow a larger input than a DHT record.
        encoded = backup["data"]
        if not isinstance(encoded, str) or len(encoded) > 5_000_000:
            raise ValueError()
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        key = hashlib.scrypt(password.encode(), salt=_unb(backup["salt"], 16), n=16384, r=8, p=1, dklen=32)
        plain = AESGCM(key).decrypt(_unb(backup["nonce"], 12), raw, b"mindinguflac-friends-backup-v1")
        data = json.loads(plain)
        if data.get("version") != 1 or not isinstance(data.get("friends"), list) or not isinstance(data.get("invites"), list):
            raise ValueError()
        _identity(data)
    except Exception as exc:
        raise ValueError("Wrong password or invalid backup") from exc
    with _lock:
        _save(data)
    start()
    return status()


def remove_friend(friend_id: str) -> dict:
    with _lock:
        data = _load()
        data["friends"] = [f for f in data["friends"] if f.get("id") != friend_id]
        _save(data)
    return status()


def paired_export() -> dict | None:
    """Snapshot only for the user's already-approved, TLS-pinned device pair."""
    with _lock:
        if not _path().exists():
            return None
        data = _load()
        return {key: data[key] for key in ("version", "name", "bio", "photo", "profile_updated", "signing_seed", "exchange_seed",
                                            "share_activity", "friends", "invites") if key in data}


def paired_import(remote: dict, from_desktop: bool) -> None:
    if not isinstance(remote, dict) or remote.get("version") != 1:
        return
    try:
        _identity(remote)
        if not isinstance(remote.get("friends"), list) or not isinstance(remote.get("invites"), list):
            return
    except Exception:
        return
    with _lock:
        existed = _path().exists()
        local = _load()
        if _identity(local)[0] != _identity(remote)[0]:
            local_has_social = bool(local["friends"] or local["invites"])
            remote_has_social = bool(remote["friends"] or remote["invites"])
            if local_has_social and remote_has_social:
                local["sync_warning"] = "Paired devices have different friend identities; neither was overwritten."
                _save(local)
                return
            if not existed or (remote_has_social and not local_has_social) or (from_desktop and not local_has_social):
                adopted = json.loads(json.dumps(remote))
                adopted["recovery_source"] = "paired device"
                adopted.pop("network", None)
                _save(adopted)
                _wake.set()
            return
        # Merge messages rather than overwriting either device's offline queue.
        changed = False
        if float(remote.get("profile_updated") or 0) > float(local.get("profile_updated") or 0):
            for key in ("name", "bio", "photo", "share_activity", "profile_updated"):
                if key in remote:
                    local[key] = remote[key]
            changed = True
        for incoming in remote["friends"]:
            if not isinstance(incoming, dict) or not incoming.get("id"):
                continue
            current = next((f for f in local["friends"] if f.get("id") == incoming["id"]), None)
            if current is None:
                local["friends"].append(incoming)
                changed = True
                continue
            known = {m.get("id"): m for m in current.get("messages", [])}
            for message in incoming.get("messages", []):
                if not isinstance(message, dict) or not message.get("id"):
                    continue
                if message["id"] not in known:
                    current.setdefault("messages", []).append(message)
                    known[message["id"]] = message
                    changed = True
                elif message.get("delivered") and not known[message["id"]].get("delivered"):
                    known[message["id"]]["delivered"] = True
                    changed = True
                if message["id"] in known and message.get("deleted") and not known[message["id"]].get("deleted"):
                    known[message["id"]].update(text="", deleted=True, deletion_delivered=bool(message.get("deletion_delivered")))
                    known[message["id"]].pop("track", None)
                    known[message["id"]].pop("jam_id", None)
                    changed = True
                if message["id"] in known and message.get("deletion_delivered") and not known[message["id"]].get("deletion_delivered"):
                    known[message["id"]]["deletion_delivered"] = True
                    changed = True
            current["messages"] = _retain_messages(sorted(current.get("messages", []), key=lambda m: m.get("time", 0)))
            if incoming.get("last_seen", 0) > current.get("last_seen", 0):
                for key in ("last_seen", "activity", "name", "bio", "photo", "photo_hash", "status"):
                    if key in incoming:
                        current[key] = incoming[key]
                changed = True
        tokens = {invite.get("token") for invite in local["invites"]}
        for invite in remote["invites"]:
            if isinstance(invite, dict) and invite.get("token") and invite["token"] not in tokens:
                local["invites"].append(invite)
                changed = True
        if changed:
            _save(local)
            _wake.set()


def create_invite() -> str:
    with _lock:
        data = _load()
        if not data.get("name"):
            raise ValueError("Choose your profile name first")
        signing, exchange = _identity(data)
        token = _b(secrets.token_bytes(32))
        data["invites"] = (data.get("invites", []) + [{"token": token, "created": time.time()}])[-20:]
        _save(data)
        payload = {"v": 1, "name": data["name"], "key": signing, "exchange": exchange, "token": token}
    _wake.set()
    # example.com is reserved for documentation. The invitation is in the
    # fragment, so browsers do not send it to a web server if not intercepted.
    return "https://mindinguflac.example.com/friend#" + _b(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())


def parse_invite(link: str) -> dict:
    text = str(link or "").strip()
    # WhatsApp's Copy action can copy the whole message, not just the URL.
    match = re.search(r'(?:https://mindinguflac\.example\.com/friend\#|mindinguflac://friend/)[A-Za-z0-9_-]+', text)
    if match:
        text = match.group(0)
    parsed = urlparse(text)
    if parsed.scheme == "mindinguflac" and parsed.netloc == "friend" and parsed.path.startswith("/"):
        encoded = parsed.path[1:]
    elif parsed.scheme == "https" and parsed.netloc == "mindinguflac.example.com" and parsed.path == "/friend" and not parsed.query:
        encoded = parsed.fragment
    else:
        raise ValueError("Not a Mindinguflac friend invitation")
    try:
        value = json.loads(_unb(encoded))
        if value.get("v") != 1 or not isinstance(value.get("name"), str) or not (1 <= len(value["name"]) <= 40):
            raise ValueError()
        for field in ("key", "exchange", "token"):
            _unb(value[field], 32)
        return value
    except Exception as exc:
        raise ValueError("Invalid friend invitation") from exc


def add_friend(link: str) -> dict:
    invite = parse_invite(link)
    with _lock:
        data = _load()
        if not data.get("name"):
            raise ValueError("Choose your profile name first")
        own, _ = _identity(data)
        if invite["key"] == own:
            raise ValueError("This is your own invitation")
        if any(f["id"] == invite["key"] for f in data["friends"]):
            raise ValueError("This friend is already added")
        data["friends"].append({"id": invite["key"], "exchange_key": invite["exchange"], "name": invite["name"],
                                "status": "pending", "request": invite["token"], "messages": [], "activity": None})
        _save(data)
    start()
    _wake.set()
    return status()


def accept_sender(friend_id: str) -> dict:
    with _lock:
        data = _load()
        friend = next((item for item in data["friends"] if item["id"] == friend_id), None)
        if friend is None:
            raise ValueError("Message sender not found")
        friend.pop("incoming_only", None)
        _save(data)
    _wake.set()
    return status()


def add_verified_nearby(peer: dict) -> None:
    """Add a peer only after the nearby request/accept handshake verifies."""
    key, exchange, name = peer.get("id"), peer.get("exchange"), str(peer.get("name") or "").strip()
    _unb(key, 32)
    _unb(exchange, 32)
    if not name or len(name) > 40:
        raise ValueError("Invalid nearby profile")
    with _lock:
        data = _load()
        if key == _identity(data)[0]:
            return
        if not any(friend["id"] == key for friend in data["friends"]):
            data["friends"].append({"id": key, "exchange_key": exchange, "name": name,
                                    "status": "pending", "messages": [], "activity": None})
            _save(data)
    start()
    _wake.set()


def _track(value: dict | None) -> dict | None:
    if not isinstance(value, dict):
        return None
    def limited(key: str, count: int) -> str:
        return str(value.get(key) or "").strip().encode("utf-8")[:count].decode("utf-8", "ignore")
    result = {"title": limited("title", 80), "artist": limited("artist", 80),
              "album": limited("album", 60), "spotify_id": limited("spotify_id", 64)}
    if not result["title"] or not result["artist"]:
        return None
    if not result["spotify_id"].isalnum():
        result["spotify_id"] = ""
    artwork = str(value.get("artwork_url") or "").strip()
    if artwork.startswith("/api/image?"):
        artwork = parse_qs(urlparse(artwork).query).get("url", [""])[0]
    parsed = urlparse(artwork)
    if parsed.scheme == "https" and parsed.hostname and len(artwork) <= 160:
        result["artwork_url"] = artwork
    return result


def send_message(friend_id: str, text: str, track: dict | None = None, jam_id: str = "") -> dict:
    text = str(text or "").strip()
    track = _track(track)
    if (not text and not track) or len(text.encode("utf-8")) > 240:
        raise ValueError("Message must be 1–240 bytes")
    with _lock:
        data = _load()
        friend = next((f for f in data["friends"] if f["id"] == friend_id), None)
        if not friend:
            raise ValueError("Friend not found")
        message = {"id": _b(secrets.token_bytes(9)), "text": text, "time": time.time(), "from_me": True, "delivered": False}
        if track:
            message["track"] = track
        if jam_id:
            message["jam_id"] = jam_id
        try:
            _encrypt(data, friend["exchange_key"], {"v": 1, "name": data["name"], "at": int(time.time()),
                                                     "messages": [{k: v for k, v in message.items() if k not in {"from_me", "delivered"}}]})
        except ValueError as exc:
            raise ValueError("Message and song details are too long to send together") from exc
        friend["messages"].append(message)
        friend["messages"] = _retain_messages(friend["messages"])
        _save(data)
    _wake.set()
    return status()


def delete_message(friend_id: str, message_id: str) -> dict:
    with _lock:
        data = _load()
        friend = next((f for f in data["friends"] if f["id"] == friend_id), None)
        message = next((m for m in friend.get("messages", []) if m.get("id") == message_id), None) if friend else None
        if not message or not message.get("from_me"):
            raise ValueError("You can only delete your own messages")
        message.update(text="", deleted=True, deletion_delivered=False)
        message.pop("track", None)
        message.pop("jam_id", None)
        _save(data)
    _wake.set()
    return status()


def start_jam(friend_id: str = "") -> dict:
    with _lock:
        data = _load()
        if friend_id and not any(friend.get("id") == friend_id for friend in data["friends"]):
            raise ValueError("Friend not found")
        jam = data.get("jam_host") or {"id": _b(secrets.token_bytes(12)), "invited": [], "track": None,
                                       "playing": False, "position": 0, "at": time.time()}
        if friend_id and friend_id not in jam["invited"]:
            jam["invited"].append(friend_id)
        data["jam_joined"] = None
        data["jam_host"] = jam
        _save(data)
    return send_message(friend_id, "Join my Mindingu Jam", jam_id=jam["id"]) if friend_id else status()


def _queue_entry(value: dict) -> dict | None:
    if not isinstance(value, dict):
        return None
    track = _track(value.get("track"))
    entry_id = str(value.get("id") or "")[:48]
    if not track or not entry_id:
        return None
    return {"id": entry_id, "track": track,
            "added_by": str(value.get("added_by") or "Friend")[:40],
            "added_by_id": str(value.get("added_by_id") or "")[:44]}


def update_jam(jam_id: str, track: dict | None, position: float, playing: bool,
               queue: list | None = None, current_id: str = "") -> dict:
    with _lock:
        data = _load()
        jam = data.get("jam_host")
        if not jam or jam.get("id") != jam_id:
            raise ValueError("Jam is no longer active")
        try:
            seconds = max(0.0, min(float(position), 86400.0))
        except (TypeError, ValueError):
            seconds = 0.0
        jam.update(track=_track(track), position=seconds, playing=bool(playing), at=time.time())
        if isinstance(queue, list):
            entries = [entry for value in queue[:500] if (entry := _queue_entry(value))]
            seen = {entry["id"] for entry in entries}
            for pending in jam.get("queue", []):
                if pending.get("pending_host") and pending.get("id") not in seen:
                    entries.append(pending)
            jam["queue"] = entries
            jam["current_id"] = str(current_id or "")[:48]
        _save(data)
    _wake.set()
    return status()


def _end_hosted_jam(data: dict) -> None:
    host = data.get("jam_host") or {}
    for peer in data["friends"]:
        if peer["id"] in host.get("invited", []):
            peer["last_ended_jam"] = host["id"]
    data["jam_host"] = None


def join_jam(friend_id: str, jam_id: str) -> dict:
    with _lock:
        data = _load()
        friend = next((f for f in data["friends"] if f["id"] == friend_id), None)
        if not friend or not any(m.get("jam_id") == jam_id and not m.get("from_me") for m in friend["messages"]):
            raise ValueError("Jam invitation not found")
        _end_hosted_jam(data)
        if jam_id in friend.get("ended_jams", []):
            raise ValueError("This Jam has ended")
        data["jam_joined"] = {"host": friend_id, "id": jam_id, "pending": []}
        _save(data)
    _wake.set()
    return status()


def add_to_jam(track: dict) -> dict:
    item = _track(track)
    if not item:
        raise ValueError("Song needs a title and artist")
    with _lock:
        data = _load()
        entry = {"id": _b(secrets.token_bytes(9)), "track": item,
                 "added_by": data["name"], "added_by_id": _identity(data)[0]}
        if data.get("jam_host"):
            data["jam_host"].setdefault("queue", []).append({**entry, "pending_host": True})
        elif data.get("jam_joined"):
            data["jam_joined"].setdefault("pending", []).append(entry)
        else:
            raise ValueError("Join a Mindingu Jam first")
        _save(data)
    _wake.set()
    return status()


def leave_jam() -> dict:
    with _lock:
        data = _load()
        _end_hosted_jam(data)
        data["jam_joined"] = None
        _save(data)
    _wake.set()
    return status()


def set_activity(track: dict | None) -> None:
    with _lock:
        data = _load()
        data["activity"] = _track(track) or {"title": "", "artist": "", "album": "", "spotify_id": ""}
        data["activity"]["time"] = time.time()
        _save(data)
    _wake.set()


def _retain_messages(messages: list[dict]) -> list[dict]:
    """Never discard queued outgoing messages when trimming old history."""
    cutoff = max(0, len(messages) - 100)
    return [message for index, message in enumerate(messages)
            if index >= cutoff or (message.get("from_me") and (not message.get("delivered") or
                                                                message.get("deleted") and not message.get("deletion_delivered")))]


def _friend_salt(recipient: str) -> bytes:
    return hashlib.sha256(b"mindinguflac-friend-v1:" + _unb(recipient, 32)).digest()[:20]


def _photo_salt(recipient: str) -> bytes:
    return hashlib.sha256(b"mindinguflac-photo-v1:" + _unb(recipient, 32)).digest()[:20]


def _queue_salt(recipient: str, jam_id: str, digest: str, index: int) -> bytes:
    return hashlib.sha256(b"mindinguflac-jam-queue-v1:" + _unb(recipient, 32) + jam_id.encode() + digest.encode() + str(index).encode()).digest()[:20]


def _queue_chunks(jam: dict) -> tuple[str, list[bytes]]:
    raw = json.dumps(jam.get("queue", []), ensure_ascii=False, separators=(",", ":")).encode()
    compressed = zlib.compress(raw, 9)
    return hashlib.sha256(compressed).hexdigest(), [compressed[i:i + 350] for i in range(0, len(compressed), 350)]


def _request_value(data: dict, friend: dict) -> str:
    signing, exchange = _identity(data)
    payload = _encrypt(data, friend["exchange_key"], {"name": data["name"], "time": int(time.time())})
    signature = Ed25519PrivateKey.from_private_bytes(_unb(data["signing_seed"], 32)).sign(
        (signing + "." + exchange + "." + payload).encode())
    return json.dumps({"key": signing, "exchange": exchange, "data": payload, "signature": _b(signature)}, separators=(",", ":"))


def _read_request(data: dict, value: str) -> dict:
    request = json.loads(value)
    signing, exchange, payload = (request[k] for k in ("key", "exchange", "data"))
    Ed25519PublicKey.from_public_bytes(_unb(signing, 32)).verify(
        _unb(request["signature"], 64), (signing + "." + exchange + "." + payload).encode())
    info = _decrypt(data, exchange, payload)
    name = str(info.get("name") or "").strip()
    if not name or len(name) > 40:
        raise ValueError("Invalid friend name")
    return {"id": signing, "exchange_key": exchange, "name": name, "status": "pending",
            "messages": [], "activity": None}


def _packet(data: dict, friend: dict) -> str:
    messages = friend.get("messages", [])
    outgoing = [message for message in messages if message.get("from_me") and not message.get("delivered") and not message.get("deleted")]
    ack = [message["id"] for message in messages if not message.get("from_me")][-12:]
    activity = data.get("activity") if data.get("share_activity", True) and not friend.get("incoming_only") else None
    if activity:
        original_activity = activity
        activity = {k: (str(original_activity.get(k) or "")[:45] if k != "time" else original_activity.get(k))
                    for k in ("title", "artist", "album", "spotify_id", "time")}
        if original_activity.get("artwork_url"):
            activity["artwork_url"] = original_activity["artwork_url"]
    packet = {"v": 1, "name": data["name"], "activity": activity, "ack": ack, "at": int(time.time())}
    packet["deletions"] = [m["id"] for m in messages if m.get("from_me") and m.get("deleted") and not m.get("deletion_delivered")][:10]
    packet["deletion_ack"] = [m["id"] for m in messages if not m.get("from_me") and m.get("deleted")][-10:]
    packet["messages"] = []
    # Publish as many queued messages as fit in one DHT record. This lets the
    # recipient retrieve a batch even after the sender closes the app.
    for message in outgoing:
        packet["messages"].append({k: message[k] for k in ("id", "text", "time", "track", "jam_id") if k in message})
        try:
            _encrypt(data, friend["exchange_key"], packet)
        except ValueError:
            packet["messages"].pop()
            break
    if outgoing and not packet["messages"]:
        packet["activity"] = None
        packet["ack"] = ack[-4:]
        packet["deletion_ack"] = packet["deletion_ack"][-4:]
        packet["messages"] = [{k: outgoing[0][k] for k in ("id", "text", "time", "track", "jam_id") if k in outgoing[0]}]
    host = data.get("jam_host") or {}
    if friend["id"] in host.get("invited", []):
        packet["jam"] = {k: host.get(k) for k in ("id", "track", "position", "playing", "at")}
        digest, chunks = _queue_chunks(host)
        packet["jam"].update(queue_hash=digest, queue_parts=len(chunks), current_id=host.get("current_id", ""),
                             accepted=host.get("accepted_actions", [])[-12:])
        packet["jam"]["participants"] = [{"id": peer["id"], "name": peer["name"]} for peer in data.get("friends", [])
                                         if peer.get("joining") == host.get("id")][:4]
    # An offline guest can still be in an older session when the host starts another.
    guest_session = friend.get("joining")
    ended = friend.get("last_ended_jam")
    if guest_session and guest_session != host.get("id"):
        ended = guest_session
    if ended:
        packet["jam_ended"] = ended
    joined = data.get("jam_joined") or {}
    if joined.get("host") == friend["id"]:
        packet["joining"] = joined.get("id")
        remote_jam = friend.get("jam") or {}
        if "queue" in remote_jam:
            packet["queue_ack"] = remote_jam.get("queue_hash", "")
        if joined.get("pending"):
            packet["jam_add"] = joined["pending"][0]
    if friend.get("photo_hash"):
        packet["photo_ack"] = friend["photo_hash"]
    packet["bio"] = data.get("bio", "")
    packet["photo_hash"] = hashlib.sha256(data.get("photo", "").encode()).hexdigest() if data.get("photo") else ""
    try:
        return _encrypt(data, friend["exchange_key"], packet)
    except ValueError:
        if isinstance(packet.get("activity"), dict) and packet["activity"].pop("artwork_url", None):
            try:
                return _encrypt(data, friend["exchange_key"], packet)
            except ValueError:
                pass
        # Preserve the message when Unicode metadata would exceed a DHT record.
        packet["activity"] = None
        packet["ack"] = ack[-4:]
        packet.pop("bio", None)
        packet.pop("photo_hash", None)
        try:
            return _encrypt(data, friend["exchange_key"], packet)
        except ValueError:
            if isinstance(packet.get("jam"), dict):
                packet["jam"].pop("participants", None)
                try:
                    return _encrypt(data, friend["exchange_key"], packet)
                except ValueError:
                    pass
            # Deliver messages first; the next publication carries jam state.
            packet.pop("jam", None)
            return _encrypt(data, friend["exchange_key"], packet)


def _receive(friend_id: str, packet: dict) -> None:
    if packet.get("v") != 1:
        raise ValueError("Unsupported friend packet")
    notifications = []
    with _lock:
        data = _load()
        friend = next((f for f in data["friends"] if f["id"] == friend_id), None)
        if not friend:
            return
        friend["status"] = "connected"
        try:
            published = float(packet.get("at") or 0)
        except (ValueError, TypeError):
            return
        if published <= 0 or published > time.time() + 300 or published < friend.get("last_seen", 0):
            return
        friend["last_seen"] = published
        ended = packet.get("jam_ended")
        if isinstance(ended, str) and 0 < len(ended) <= 32:
            history = friend.setdefault("ended_jams", [])
            if ended not in history:
                friend["ended_jams"] = (history + [ended])[-100:]
            joined = data.get("jam_joined") or {}
            if joined.get("host") == friend_id and joined.get("id") == ended:
                data["jam_joined"] = None
        jam = packet.get("jam")
        if isinstance(jam, dict) and isinstance(jam.get("id"), str) and len(jam["id"]) <= 32:
            try:
                position = float(jam.get("position") or 0)
                jam_at = float(jam.get("at") or 0)
                if not math.isfinite(position) or not math.isfinite(jam_at):
                    raise ValueError()
            except (TypeError, ValueError):
                position, jam_at = 0, 0
            previous = friend.get("jam") or {}
            participants = jam.get("participants") if isinstance(jam.get("participants"), list) else []
            friend["jam"] = {"id": jam["id"], "track": _track(jam.get("track")),
                             "position": max(0.0, min(position, 86400.0)),
                             "playing": bool(jam.get("playing")), "at": jam_at,
                             "queue_hash": str(jam.get("queue_hash") or "")[:64],
                             "queue_parts": max(0, min(int(jam.get("queue_parts") or 0), 64)),
                             "current_id": str(jam.get("current_id") or "")[:48],
                             "participants": [{"id": str(p.get("id") or "")[:44], "name": str(p.get("name") or "")[:40]}
                                              for p in participants[:4] if isinstance(p, dict)]}
            if previous.get("queue_hash") == friend["jam"]["queue_hash"] and "queue" in previous:
                friend["jam"]["queue"] = previous["queue"]
            joined = data.get("jam_joined") or {}
            if joined.get("host") == friend_id and joined.get("id") == jam["id"]:
                accepted = jam.get("accepted") if isinstance(jam.get("accepted"), list) else []
                joined["pending"] = [item for item in joined.get("pending", []) if item.get("id") not in accepted]
        else:
            friend.pop("jam", None)
        joining = packet.get("joining")
        friend["joining"] = str(joining)[:32] if isinstance(joining, str) else ""
        friend["queue_ack"] = str(packet.get("queue_ack") or "")[:64]
        friend["photo_ack"] = str(packet.get("photo_ack") or "")[:64]
        host = data.get("jam_host") or {}
        addition = _queue_entry(packet.get("jam_add"))
        if (addition and friend_id in host.get("invited", []) and friend["joining"] == host.get("id")):
            seen = host.setdefault("accepted_actions", [])
            if addition["id"] not in seen:
                addition.update(added_by=friend["name"], added_by_id=friend_id, pending_host=True)
                host.setdefault("queue", []).append(addition)
                host["accepted_actions"] = (seen + [addition["id"]])[-200:]
        friend.pop("request", None)
        name = str(packet.get("name") or "").strip()
        if 0 < len(name) <= 40:
            friend["name"] = name
        if isinstance(packet.get("bio"), str) and len(packet["bio"].encode("utf-8")) <= 160:
            friend["bio"] = packet["bio"]
        if "photo_hash" in packet and isinstance(packet["photo_hash"], str):
            wanted = packet["photo_hash"]
            if not wanted:
                friend.pop("photo", None)
                friend.pop("photo_hash", None)
                friend.pop("photo_pending", None)
            elif len(wanted) == 64 and all(ch in "0123456789abcdef" for ch in wanted) and wanted != friend.get("photo_hash"):
                friend["photo_pending"] = wanted
        activity = packet.get("activity")
        if isinstance(activity, dict):
            friend["activity"] = _track(activity) or {}
            try:
                friend["activity"]["time"] = float(activity.get("time") or 0)
            except (ValueError, TypeError):
                friend["activity"]["time"] = 0
        else:
            friend["activity"] = None
        ack = packet.get("ack") if isinstance(packet.get("ack"), list) else []
        deletion_ack = packet.get("deletion_ack") if isinstance(packet.get("deletion_ack"), list) else []
        for message in friend["messages"]:
            if message.get("from_me") and message.get("id") in ack:
                message["delivered"] = True
            if message.get("from_me") and message.get("deleted") and message.get("id") in deletion_ack:
                message["deletion_delivered"] = True
        deletions = packet.get("deletions") if isinstance(packet.get("deletions"), list) else []
        for message_id in deletions[:10]:
            if not isinstance(message_id, str) or not (0 < len(message_id) <= 24):
                continue
            item = next((m for m in friend["messages"] if m.get("id") == message_id), None)
            if item and not item.get("from_me"):
                item.update(text="", deleted=True)
                item.pop("track", None)
                item.pop("jam_id", None)
            elif not item:
                friend["messages"].append({"id": message_id, "text": "", "deleted": True, "time": published, "from_me": False})
        incoming_items = packet.get("messages") if isinstance(packet.get("messages"), list) else [packet.get("message")]
        for incoming in incoming_items[:20]:
            if not isinstance(incoming, dict):
                continue
            message_id = str(incoming.get("id") or "")
            text = str(incoming.get("text") or "")
            track = _track(incoming.get("track"))
            jam_id = str(incoming.get("jam_id") or "")[:32]
            if (0 < len(message_id) <= 24 and (text or track) and len(text.encode("utf-8")) <= 240
                    and not any(m.get("id") == message_id for m in friend["messages"])):
                try:
                    sent_at = float(incoming.get("time") or time.time())
                except (TypeError, ValueError):
                    sent_at = time.time()
                message = {"id": message_id, "text": text, "time": sent_at, "from_me": False}
                if track:
                    message["track"] = track
                if jam_id:
                    message["jam_id"] = jam_id
                friend["messages"].append(message)
                label = text or ("Shared a song" if track else "Sent a message")
                notifications.append(("message", friend.get("name") or "Friend", friend_id, label))
                friend["messages"] = _retain_messages(friend["messages"])
        friend["messages"] = _retain_messages(friend["messages"])
        _save(data)
    for event in notifications:
        notify_event(*event)


def _pull_friend_packet(own: str, data: dict, friend: dict) -> None:
    try:
        incoming = _get(friend["id"], _friend_salt(own))
        if incoming:
            _receive(friend["id"], _decrypt(data, friend["exchange_key"], incoming))
    except Exception:
        # A missing or invalid record from one peer must not stall other inboxes.
        return


def _cycle() -> None:
    global _invite_cursor
    with _lock:
        data = _load()
        own, _ = _identity(data)
        invites = list(data["invites"])
        friends = list(data["friends"])
    published_ids = set()
    # Publish mail before waiting on any network reads or optional media.
    for friend in friends:
        _put(_unb(data["signing_seed"], 32), _friend_salt(friend["id"]), _packet(data, friend))
        published_ids.add(friend["id"])
    if friends:
        with ThreadPoolExecutor(max_workers=min(4, len(friends))) as pool:
            for friend in friends:
                pool.submit(_pull_friend_packet, own, data, friend)
    for friend in friends:
        host = data.get("jam_host") or {}
        if friend["id"] in host.get("invited", []):
            digest, chunks = _queue_chunks(host)
            publication = (friend["id"], host["id"], digest)
            interval = 1800 if friend.get("queue_ack") == digest else 15
            if len(chunks) <= 64 and time.time() - _queue_publications.get(publication, 0) > interval:
                for index, chunk in enumerate(chunks):
                    _put(_unb(data["signing_seed"], 32), _queue_salt(friend["id"], host["id"], digest, index),
                         _encrypt(data, friend["exchange_key"], {"chunk": _b(chunk)}))
                _queue_publications[publication] = time.time()
        if friend.get("request"):
            seed = hashlib.sha256(b"mindinguflac-invitation-v1:" + _unb(friend["request"], 32)).digest()
            _put(seed, b"request", _request_value(data, friend))
    # Rotate outstanding invitations so unused links cannot stall every inbox.
    if invites:
        invites.reverse()
        batch = [invites[(_invite_cursor + i) % len(invites)] for i in range(min(2, len(invites)))]
        _invite_cursor = (_invite_cursor + len(batch)) % len(invites)
    else:
        batch = []
    for invite in batch:
        seed = hashlib.sha256(b"mindinguflac-invitation-v1:" + _unb(invite["token"], 32)).digest()
        value = _get(_record_keys(seed)[0], b"request")
        if not value:
            continue
        try:
            candidate = _read_request(data, value)
            if candidate["id"] == own:
                continue
            added = False
            with _lock:
                current = _load()
                slot = next((i for i in current["invites"] if i["token"] == invite["token"]), None)
                if not slot or candidate["id"] in slot.get("seen", []):
                    continue
                if not any(f["id"] == candidate["id"] for f in current["friends"]):
                    candidate["incoming_only"] = True
                    current["friends"].append(candidate)
                    added = True
                slot.setdefault("seen", []).append(candidate["id"])
                _save(current)
            if added:
                notify_event("friend", candidate.get("name") or "Friend", candidate["id"], "Added you as a friend")
        except Exception:
            continue
    with _lock:
        data = _load()
        friends = list(data["friends"])
    for friend in friends:
        photo = data.get("photo") or ""
        digest = hashlib.sha256(photo.encode()).hexdigest() if photo else ""
        publish_key = (friend["id"], digest)
        interval = 1800 if friend.get("photo_ack") == digest else 15
        if photo and time.time() - _photo_publications.get(publish_key, 0) > interval:
            _put(_unb(data["signing_seed"], 32), _photo_salt(friend["id"]), _encrypt(data, friend["exchange_key"], {"photo": photo}))
            _photo_publications[publish_key] = time.time()
        if friend["id"] not in published_ids:
            _put(_unb(data["signing_seed"], 32), _friend_salt(friend["id"]), _packet(data, friend))
            _pull_friend_packet(own, data, friend)
        with _lock:
            current = _load()
            item = next((f for f in current["friends"] if f["id"] == friend["id"]), None)
            jam = (item or {}).get("jam") or {}
        if jam.get("queue_parts") and jam.get("queue_hash") and "queue" not in jam:
            try:
                parts = []
                for index in range(jam["queue_parts"]):
                    record = _get(friend["id"], _queue_salt(own, jam["id"], jam["queue_hash"], index), 3)
                    if not record:
                        break
                    parts.append(_unb(_decrypt(data, friend["exchange_key"], record)["chunk"]))
                if len(parts) == jam["queue_parts"]:
                    compressed = b"".join(parts)
                    if hashlib.sha256(compressed).hexdigest() != jam["queue_hash"]:
                        raise ValueError("Queue hash mismatch")
                    inflater = zlib.decompressobj()
                    raw = inflater.decompress(compressed, 512_000)
                    if inflater.unconsumed_tail or not inflater.eof:
                        raise ValueError("Queue too large")
                    decoded = json.loads(raw)
                    queue = [entry for value in decoded[:500] if (entry := _queue_entry(value))] if isinstance(decoded, list) else []
                    with _lock:
                        current = _load()
                        item = next((f for f in current["friends"] if f["id"] == friend["id"]), None)
                        if item and (item.get("jam") or {}).get("queue_hash") == jam["queue_hash"]:
                            item["jam"]["queue"] = queue
                            _save(current)
            except Exception:
                pass
        with _lock:
            current = _load()
            item = next((f for f in current["friends"] if f["id"] == friend["id"]), None)
            wanted = item.get("photo_pending") if item else None
        if wanted:
            try:
                encrypted_photo = _get(friend["id"], _photo_salt(own), 3)
                photo_value = _decrypt(data, friend["exchange_key"], encrypted_photo).get("photo", "") if encrypted_photo else ""
                if photo_value and hashlib.sha256(photo_value.encode()).hexdigest() == wanted:
                    with _lock:
                        current = _load()
                        item = next((f for f in current["friends"] if f["id"] == friend["id"]), None)
                        if item and item.get("photo_pending") == wanted:
                            item["photo"] = photo_value
                            item["photo_hash"] = wanted
                            item.pop("photo_pending", None)
                            _save(current)
            except Exception:
                pass


def start() -> None:
    global _worker_started
    with _lock:
        if _worker_started:
            return
        _worker_started = True
    def run():
        if os.environ.get("MINDINGUFLAC_ANDROID") == "1":
            from java import jclass
            should_poll = jclass("com.mindinguflac.android.FriendsPeerService").shouldPoll
        else:
            should_poll = lambda: True
        while True:
            if not should_poll():
                _wake.wait(4)
                _wake.clear()
                continue
            try:
                _cycle()
                state = "online" if json.loads(str(_engine().runtimeStatus())).get("dht_nodes", 0) else "connecting"
            except Exception:
                state = "unavailable"
            try:
                with _lock:
                    data = _load()
                    if data.get("network") != state:
                        data["network"] = state
                        _save(data)
            except Exception:
                pass
            _wake.wait(4)
            _wake.clear()
    threading.Thread(target=run, daemon=True, name="friends-discovery").start()
