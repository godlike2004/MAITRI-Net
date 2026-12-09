"""Password hashing, JWT/refresh tokens, cookies and a small in-memory login throttle."""
import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from backend.config import settings

ACCESS_COOKIE = "maitri_access"
REFRESH_COOKIE = "maitri_refresh"
ALGO = "HS256"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_ph = PasswordHasher()   # argon2id defaults
_DUMMY_HASH = _ph.hash("not-a-real-password")   # used to equalise timing for unknown users


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, pw_hash: str | None) -> bool:
    """Constant-ish time: verifies against a dummy hash when the user does not exist."""
    try:
        return _ph.verify(pw_hash or _DUMMY_HASH, pw) and pw_hash is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_problem(pw: str, email: str = "") -> str | None:
    """Return a human-readable problem with the password, or None if acceptable."""
    if len(pw) < settings.min_password_length:
        return f"Password must be at least {settings.min_password_length} characters."
    if len(set(pw)) < 5:
        return "Password is too repetitive."
    if email and pw.lower() in (email.lower(), email.split("@")[0].lower()):
        return "Password must not match your email."
    if pw.lower() in {"password123", "password1234", "1234567890", "qwertyuiop", "administrator"}:
        return "Password is too common."
    return None


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email or "")) and len(email) <= 255


def generate_temp_password() -> str:
    return secrets.token_urlsafe(12)


# ---------------------------------------------------------------- tokens
def create_access_token(user: dict) -> str:
    now = int(time.time())
    return jwt.encode({"sub": str(user["id"]), "role": user["role"], "type": "access", "iat": now,
                       "exp": now + settings.access_ttl_min * 60}, settings.secret_key, algorithm=ALGO)


def decode_access_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=[ALGO])
        return data if data.get("type") == "access" else None
    except jwt.PyJWTError:
        return None


def new_refresh_token() -> tuple[str, str, float]:
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw), time.time() + settings.refresh_ttl_days * 86400


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def set_auth_cookies(response, access: str, refresh: str):
    common = dict(httponly=True, secure=settings.cookie_secure, samesite="strict")
    response.set_cookie(ACCESS_COOKIE, access, max_age=settings.access_ttl_min * 60, path="/", **common)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=settings.refresh_ttl_days * 86400, path="/api/auth", **common)


def clear_auth_cookies(response):
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


# ------------------------------------------------------------ rate limit
class RateLimiter:
    """Sliding-window limiter keyed by string (client IP). Process-local; fine for one-machine deployments."""

    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: int = 60) -> bool:
        now = time.time()
        with self.lock:
            q = self.hits[key]
            while q and q[0] < now - window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self.lock:
            self.hits.clear()


login_limiter = RateLimiter()


def client_ip(request) -> str:
    """Peer address. Behind our own reverse proxy (MAITRI_TRUST_PROXY=true) use the RIGHTMOST X-Forwarded-For entry,
    i.e. the one the trusted proxy appended; never trust it when the app is exposed directly."""
    if settings.trust_proxy:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd.strip():
            return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"
