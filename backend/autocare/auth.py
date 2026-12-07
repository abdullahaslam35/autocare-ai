"""Passwords and sign-in tokens.

Passwords: Argon2id (memory-hard) when the `argon2-cffi` package is installed, otherwise
PBKDF2-SHA256 (stdlib). Old PBKDF2 hashes keep working and are upgraded to Argon2id the next
time the user signs in (KAN-29). Tokens carry a random `jti` so a sign-out can revoke them (KAN-50).

Roles:
  owner     vehicle owner (every user story in the proposal)
  mechanic  contributes advice notes, which an admin must approve before use
  admin     manages manuals, reviews mechanic notes, assigns roles, sees usage stats
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

ROLES = ("owner", "mechanic", "admin")
TOKEN_TTL_S = 7 * 24 * 3600
_ITER = 240_000


try:                                   # optional dependency: pip install argon2-cffi
    from argon2 import PasswordHasher as _PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError
    # OWASP-recommended Argon2id parameters: 19 MiB memory, 2 passes, 1 lane.
    _ARGON2 = _PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
except ImportError:                    # pragma: no cover - depends on the machine
    _ARGON2 = None


def password_algorithm() -> str:
    return "argon2id" if _ARGON2 else "pbkdf2_sha256"


def _pbkdf2_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2_sha256${_ITER}${salt.hex()}${dk.hex()}"


def hash_password(password: str) -> str:
    if _ARGON2:
        return _ARGON2.hash(password)
    return _pbkdf2_hash(password)


def needs_rehash(stored: str) -> bool:
    """True when a stored hash should be replaced with the current algorithm/parameters."""
    if not _ARGON2:
        return False
    if not (stored or "").startswith("$argon2id$"):
        return True
    try:
        return _ARGON2.check_needs_rehash(stored)
    except Exception:
        return True


def verify_password(password: str, stored: str) -> bool:
    stored = stored or ""
    if stored.startswith("$argon2"):
        if not _ARGON2:
            return False
        try:
            return _ARGON2.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    try:
        algo, iters, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, TypeError):
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def secret_key() -> bytes:
    key = os.getenv("AUTOCARE_SECRET_KEY")
    if key:
        return key.encode()
    # Dev fallback: stable per machine so restarts don't sign everyone out.
    path = os.path.join(os.path.dirname(__file__), "..", ".secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip().encode()


def make_token(user_id: str, role: str, key: bytes | None = None, ttl_s: int = TOKEN_TTL_S) -> str:
    payload = _b64(json.dumps({"sub": user_id, "role": role, "exp": int(time.time()) + ttl_s,
                               "jti": secrets.token_hex(8)}).encode())
    sig = _b64(hmac.new(key or secret_key(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str, key: bytes | None = None) -> dict | None:
    """Return {"sub", "role", "exp", "jti"} if the token is genuine and unexpired, else None."""
    try:
        payload, sig = token.split(".")
        good = _b64(hmac.new(key or secret_key(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(payload))
        if data.get("exp", 0) < time.time() or data.get("role") not in ROLES:
            return None
        return data
    except (ValueError, json.JSONDecodeError):
        return None
