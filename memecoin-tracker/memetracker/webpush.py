"""Web Push (RFC 8030/8291/8292) ohne Zusatzbibliotheken außer ``cryptography``.

Damit schickt der Server Push-Benachrichtigungen an die iPhone-App (Safari Web Push ab iOS 16.4)
und an Desktop-Browser. Ablauf pro Nachricht:
  1. Payload mit dem Schlüssel des Geräts verschlüsseln (aes128gcm, RFC 8291)
  2. Server per VAPID-JWT ausweisen (RFC 8292)
  3. POST an den Push-Dienst des Geräts (bei Apple: web.push.apple.com)
"""
from __future__ import annotations

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    AVAILABLE = True
    IMPORT_ERROR = ""
except ImportError as exc:  # pragma: no cover - abhängig von der Installation
    AVAILABLE = False
    IMPORT_ERROR = f"Paket 'cryptography' fehlt ({exc}). Installieren mit: pip install cryptography"

RECORD_SIZE = 4096


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    text = text.strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---------------------------------------------------------------------------
# Schlüssel
# ---------------------------------------------------------------------------
def generate_private_key():
    return ec.generate_private_key(ec.SECP256R1())


def private_key_to_pem(key) -> str:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode("ascii")


def private_key_from_pem(pem: str):
    return serialization.load_pem_private_key(pem.encode("ascii"), password=None)


def public_key_bytes(key) -> bytes:
    """Unkomprimierter P-256-Punkt (65 Bytes), so wie Browser ihn als applicationServerKey erwarten."""
    pub = key.public_key() if hasattr(key, "public_key") else key
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def private_key_from_raw(raw: bytes):
    return ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1())


# ---------------------------------------------------------------------------
# Verschlüsselung (RFC 8291, aes128gcm)
# ---------------------------------------------------------------------------
def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def encrypt(plaintext: bytes, ua_public_b64: str, auth_secret_b64: str, *,
            salt: Optional[bytes] = None, sender_private=None) -> bytes:
    """Verschlüsselt ``plaintext`` für ein Gerät (p256dh + auth aus dessen Push-Subscription)."""
    ua_public = b64url_decode(ua_public_b64)
    auth_secret = b64url_decode(auth_secret_b64)
    if len(ua_public) != 65 or len(auth_secret) < 16:
        raise ValueError("Ungültige Push-Subscription-Schlüssel")
    salt = salt or os.urandom(16)
    sender_private = sender_private or generate_private_key()
    as_public = public_key_bytes(sender_private)

    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    ecdh_secret = sender_private.exchange(ec.ECDH(), peer)
    ikm = _hkdf(auth_secret, ecdh_secret, b"WebPush: info\x00" + ua_public + as_public, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)

    if len(plaintext) + 17 > RECORD_SIZE:
        raise ValueError("Push-Nachricht zu groß")
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b"\x02", None)  # 0x02 = letzter Record
    header = salt + struct.pack("!IB", RECORD_SIZE, len(as_public)) + as_public
    return header + ciphertext


def decrypt(body: bytes, ua_private, auth_secret_b64: str) -> bytes:
    """Gegenstück zu encrypt() – nur für Tests (so entschlüsselt der Browser)."""
    salt, idlen = body[:16], body[20]  # Bytes 16-19: Record-Größe
    as_public = body[21:21 + idlen]
    ciphertext = body[21 + idlen:]
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public)
    ecdh_secret = ua_private.exchange(ec.ECDH(), peer)
    ua_public = public_key_bytes(ua_private)
    ikm = _hkdf(b64url_decode(auth_secret_b64), ecdh_secret, b"WebPush: info\x00" + ua_public + as_public, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    padded = AESGCM(cek).decrypt(nonce, ciphertext, None)
    return padded.rstrip(b"\x00")[:-1]


# ---------------------------------------------------------------------------
# VAPID (RFC 8292)
# ---------------------------------------------------------------------------
def vapid_header(endpoint: str, private_key, contact: str, now: Optional[float] = None) -> str:
    url = urllib.parse.urlparse(endpoint)
    claims = {
        "aud": f"{url.scheme}://{url.netloc}",
        "exp": int((now or time.time()) + 3000),  # < 1 h, damit es auch Apple akzeptiert
        "sub": contact,
    }
    header = {"typ": "JWT", "alg": "ES256"}
    signing_input = (b64url_encode(json.dumps(header, separators=(",", ":")).encode()) + "."
                     + b64url_encode(json.dumps(claims, separators=(",", ":")).encode()))
    der = private_key.sign(signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    token = signing_input + "." + b64url_encode(signature)
    return f"vapid t={token}, k={b64url_encode(public_key_bytes(private_key))}"


# ---------------------------------------------------------------------------
# Senden
# ---------------------------------------------------------------------------
def send(subscription: Dict[str, Any], payload: Dict[str, Any], private_key, contact: str,
         ttl: int = 3600, urgency: str = "high", timeout: float = 15.0) -> Tuple[int, str]:
    """Schickt eine Nachricht. Rückgabe: (HTTP-Status, Text). 201 = angenommen, 404/410 = Gerät abgemeldet."""
    endpoint = subscription["endpoint"]
    if not endpoint.startswith("https://"):
        return 0, "Endpoint ist kein HTTPS"
    keys = subscription.get("keys") or {}
    body = encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8"), keys.get("p256dh", ""),
                   keys.get("auth", ""))
    req = urllib.request.Request(endpoint, data=body, method="POST", headers={
        "Authorization": vapid_header(endpoint, private_key, contact),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(ttl),
        "Urgency": urgency,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")[:300]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:300]
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        return 0, str(exc)
