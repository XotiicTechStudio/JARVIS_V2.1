"""Friend codes and message encryption (AES-256-GCM, keys derived with HKDF-SHA256).

A friend code holds 160 random bits. Both sides derive the same relay topic and key from it,
so whoever holds the code can read and write the chat: share it only with that friend."""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PREFIX = "JRV"
SECRET_BYTES = 20
MAX_BODY = 3800  # ntfy keeps messages up to 4096 bytes inline


@dataclass(frozen=True)
class Keys:
    topic: str
    key: bytes


def new_secret() -> bytes:
    return secrets.token_bytes(SECRET_BYTES)


def to_code(secret: bytes) -> str:
    b32 = base64.b32encode(secret).decode().rstrip("=")
    return PREFIX + "-" + "-".join(b32[i:i + 4] for i in range(0, len(b32), 4))


def from_code(code: str) -> bytes:
    """'JRV-ABCD-...' (any case, spaces or dashes) -> the secret. ValueError if not valid."""
    s = "".join(ch for ch in code.upper() if ch.isalnum())
    if not s.startswith(PREFIX) or len(s) != len(PREFIX) + 32:
        raise ValueError("that is not a JARVIS friend code (it starts with JRV- and has 8 groups)")
    try:
        secret = base64.b32decode(s[len(PREFIX):])
    except ValueError:
        raise ValueError("that friend code has a typo") from None
    if len(secret) != SECRET_BYTES:
        raise ValueError("that friend code has a typo")
    return secret


def derive(secret: bytes) -> Keys:
    out = HKDF(algorithm=hashes.SHA256(), length=48, salt=b"jarvis-friends-v1",
               info=b"topic+key").derive(secret)
    return Keys("jrv-" + out[:16].hex(), out[16:])


def seal(keys: Keys, obj: dict[str, Any]) -> str:
    nonce = os.urandom(12)
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    ct = AESGCM(keys.key).encrypt(nonce, data, keys.topic.encode())
    body = "j1." + base64.urlsafe_b64encode(nonce + ct).decode().rstrip("=")
    if len(body) > MAX_BODY:
        raise ValueError("message too long")
    return body


def unseal(keys: Keys, body: str) -> dict[str, Any]:
    """Decrypts a relay message. ValueError for anything not sealed with this key."""
    if not body.startswith("j1.") or len(body) > MAX_BODY:
        raise ValueError("not a JARVIS message")
    raw = body[3:]
    try:
        blob = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        data = AESGCM(keys.key).decrypt(blob[:12], blob[12:], keys.topic.encode())
        obj = json.loads(data)
    except (InvalidTag, ValueError, IndexError):
        raise ValueError("could not decrypt") from None
    if not isinstance(obj, dict):
        raise ValueError("bad message")
    return obj


# --- at rest: Windows DPAPI, so the secret in the database is useless on another account ----
def protect(secret: bytes) -> str:
    return "dpapi:" + base64.b64encode(_dpapi(secret, True)).decode() if sys.platform == "win32" \
        else "plain:" + base64.b64encode(secret).decode()


def unprotect(stored: str) -> bytes:
    kind, _, b64 = stored.partition(":")
    blob = base64.b64decode(b64)
    if kind == "dpapi":
        return _dpapi(blob, False)
    if kind == "plain":
        return blob
    raise ValueError("unknown secret format")


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out))  # UI_FORBIDDEN
    if not ok:
        raise ValueError("Windows could not unlock the friend secret")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)
