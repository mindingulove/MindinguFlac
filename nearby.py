"""Signed local-network discovery and explicit mutual friend requests."""
from __future__ import annotations

import ipaddress
import json
import secrets
import socket
import struct
import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
import friends

GROUP = "239.255.76.19"
PORT = 37647


class NearbyService:
    def __init__(self):
        self.lock = threading.RLock()
        self.peers: dict[str, dict] = {}
        self.requests: dict[str, dict] = {}
        self.outgoing: dict[str, dict] = {}
        self.accepted: dict[str, dict] = {}
        self.sock = None
        self.error = ""

    def identity(self) -> tuple[dict, Ed25519PrivateKey]:
        with friends._lock:
            data = friends._load()
            identity, exchange = friends._identity(data)
            signing = Ed25519PrivateKey.from_private_bytes(friends._unb(data["signing_seed"], 32))
            return {"id": identity, "exchange": exchange, "name": data.get("name", "")}, signing

    @staticmethod
    def encode(identity: dict, signing: Ed25519PrivateKey, kind: str, target: str = "", request_id: str = "") -> bytes:
        body = {"v": 1, "kind": kind, **identity, "to": target, "request": request_id, "time": int(time.time())}
        raw = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        return json.dumps({"body": body, "signature": friends._b(signing.sign(raw))}, separators=(",", ":")).encode()

    @staticmethod
    def decode(raw: bytes) -> dict:
        if len(raw) > 2048:
            raise ValueError("Nearby message too large")
        packet = json.loads(raw)
        body = packet["body"]
        if body.get("v") != 1 or body.get("kind") not in {"hello", "request", "accept", "decline", "ack"}:
            raise ValueError("Invalid nearby message")
        name = body.get("name")
        if not isinstance(name, str) or not (1 <= len(name.strip()) <= 40) or abs(time.time() - float(body.get("time", 0))) > 120:
            raise ValueError("Invalid nearby profile")
        friends._unb(body["exchange"], 32)
        key = Ed25519PublicKey.from_public_bytes(friends._unb(body["id"], 32))
        signed = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        key.verify(friends._unb(packet["signature"], 64), signed)
        return body

    def send(self, kind: str, target: str = "", request_id: str = "", address: str = "") -> None:
        identity, key = self.identity()
        if not identity["name"] or self.sock is None:
            return
        packet = self.encode(identity, key, kind, target, request_id)
        destinations = [(address, PORT), (GROUP, PORT)] if address else [(GROUP, PORT), ("255.255.255.255", PORT)]
        for dest in destinations:
            try:
                self.sock.sendto(packet, dest)
            except OSError:
                pass

    def receive(self, raw: bytes, address: str) -> None:
        try:
            ip = ipaddress.ip_address(address)
            if not (ip.is_private or ip.is_link_local or ip.is_loopback):
                return
            body = self.decode(raw)
            own, _ = self.identity()
            if body["id"] == own["id"]:
                return
            kind, rid, sender = body["kind"], str(body.get("request") or ""), body["id"]
            peer = {"id": sender, "exchange": body["exchange"], "name": body["name"], "address": address, "seen": time.time()}
            if kind == "hello":
                with self.lock:
                    self.peers[sender] = peer
                return
            if body.get("to") != own["id"] or not (8 <= len(rid) <= 40):
                return
            new_request = False
            accepted_request = False
            with self.lock:
                if kind == "request":
                    if rid in self.accepted:
                        self.send("accept", sender, rid, address)
                    else:
                        new_request = rid not in self.requests
                        self.requests[rid] = {**peer, "request_id": rid}
                elif kind in ("accept", "decline"):
                    outbound = self.outgoing.get(rid)
                    if not outbound or outbound["id"] != sender:
                        return
                    if kind == "accept":
                        friends.add_verified_nearby(peer)
                        self.send("ack", sender, rid, address)
                        accepted_request = True
                    self.outgoing.pop(rid, None)
                elif kind == "ack":
                    accepted = self.accepted.get(rid)
                    if accepted and accepted["id"] == sender:
                        self.accepted.pop(rid, None)
            if new_request:
                friends.notify_event("request", peer["name"], peer["id"], "Sent you a friend request")
            if accepted_request:
                friends.notify_event("friend", peer["name"], peer["id"], "Accepted your friend request")
        except Exception:
            return

    def status(self) -> dict:
        now = time.time()
        with self.lock:
            self.peers = {key: value for key, value in self.peers.items() if now - value["seen"] < 45}
            self.requests = {key: value for key, value in self.requests.items() if now - value["seen"] < 300}
            self.outgoing = {key: value for key, value in self.outgoing.items() if now - value["seen"] < 300}
            public = lambda value: {key: value[key] for key in ("id", "name", "request_id") if key in value}
            return {"peers": [public(value) for value in self.peers.values()],
                    "requests": [public(value) for value in self.requests.values()],
                    "outgoing": [public(value) for value in self.outgoing.values()], "error": self.error}

    def request(self, peer_id: str) -> dict:
        with self.lock:
            peer = self.peers.get(peer_id)
            if not peer or time.time() - peer["seen"] > 45:
                raise ValueError("That device is no longer nearby")
            existing = next((v for v in self.outgoing.values() if v["id"] == peer_id), None)
            rid = existing["request_id"] if existing else friends._b(secrets.token_bytes(12))
            self.outgoing[rid] = {**peer, "request_id": rid, "seen": time.time()}
            self.send("request", peer_id, rid, peer["address"])
        return self.status()

    def reply(self, request_id: str, accept: bool) -> dict:
        with self.lock:
            peer = self.requests.pop(request_id, None)
            if not peer:
                raise ValueError("Friend request is no longer available")
            if accept:
                friends.add_verified_nearby(peer)
                self.accepted[request_id] = {**peer, "seen": time.time()}
            self.send("accept" if accept else "decline", peer["id"], request_id, peer["address"])
        return self.status()

    def run(self) -> None:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            sock.bind(("", PORT))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP) + socket.inet_aton("0.0.0.0"))
            sock.settimeout(1)
            self.sock = sock
            next_announce = 0.0
            while True:
                now = time.monotonic()
                if now >= next_announce:
                    self.send("hello")
                    with self.lock:
                        pending = list(self.outgoing.values())
                        accepted = list(self.accepted.values())
                    for peer in pending:
                        self.send("request", peer["id"], peer["request_id"], peer["address"])
                    for peer in accepted:
                        if time.time() - peer["seen"] < 120:
                            self.send("accept", peer["id"], peer["request_id"], peer["address"])
                    next_announce = now + 10
                try:
                    raw, (address, _) = sock.recvfrom(2049)
                    self.receive(raw, address)
                except socket.timeout:
                    pass
        except Exception as exc:
            self.error = str(exc)


_service = None
_start_lock = threading.Lock()


def service() -> NearbyService:
    global _service
    with _start_lock:
        if _service is None:
            _service = NearbyService()
            threading.Thread(target=_service.run, name="nearby-friends", daemon=True).start()
        return _service
