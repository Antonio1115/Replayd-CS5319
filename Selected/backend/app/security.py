"""Passwords, sessions, and request authentication.

* Passwords are hashed with PBKDF2-SHA256 (600,000 rounds, OWASP's current recommendation). The round
  count is stored with each hash, so older, weaker hashes are upgraded the next time that user logs in.
* Logging in creates a **server-side session**. The browser holds an HttpOnly cookie with a signed token
  that names the session; the database stores only a hash of the session id. Logging out deletes the
  session, so the token stops working immediately, and admin status or a deleted account takes effect on
  the next request rather than when a token expires.
* Because the browser sends the cookie automatically, requests that change data must also carry an
  `X-Requested-With: replayd` header, which other websites can't add to a cross-site request.
* API clients (and the test suite) may send the token in an `Authorization: Bearer` header instead.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

PBKDF2_ITERATIONS = 600_000
LEGACY_ITERATIONS = 200_000  # hashes stored as "salt$digest" before the round count was recorded
SESSION_COOKIE = "replayd_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "replayd"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


# ---- passwords ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def _parse_hash(stored: str) -> tuple[int, str, str]:
    if stored.startswith("pbkdf2_sha256$"):
        _, iterations, salt_hex, digest_hex = stored.split("$")
        return int(iterations), salt_hex, digest_hex
    salt_hex, digest_hex = stored.split("$", 1)
    return LEGACY_ITERATIONS, salt_hex, digest_hex


def verify_password(password: str, stored: str) -> bool:
    iterations, salt_hex, digest_hex = _parse_hash(stored)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), iterations)
    return hmac.compare_digest(digest.hex(), digest_hex)


def needs_rehash(stored: str) -> bool:
    return _parse_hash(stored)[0] < PBKDF2_ITERATIONS


def hash_session_id(session_id: str) -> str:
    """Sessions are stored by hash, so a leaked database can't be used to log in as anyone."""
    return hashlib.sha256(session_id.encode()).hexdigest()


def new_session_id() -> str:
    return secrets.token_urlsafe(32)


# ---- signed tokens -----------------------------------------------------------------------


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    is_admin: bool = False


class TokenSigner:
    """HMAC-signed, expiring tokens: login sessions and short-lived values such as OAuth 'state'."""

    def __init__(self, secret: str):
        self._secret = secret.encode()

    def _sign(self, body: str) -> str:
        return _b64encode(hmac.new(self._secret, body.encode(), hashlib.sha256).digest())

    def sign_claims(self, claims: dict, ttl_seconds: int) -> str:
        body = _b64encode(json.dumps({**claims, "exp": int(time.time()) + ttl_seconds}).encode())
        return f"{body}.{self._sign(body)}"

    def read_claims(self, token: str) -> dict | None:
        body, _, signature = token.partition(".")
        if not signature or not hmac.compare_digest(signature, self._sign(body)):
            return None
        try:
            claims = json.loads(_b64decode(body))
            return claims if claims["exp"] >= time.time() else None
        except (ValueError, KeyError, TypeError):
            return None

    def issue_session(self, session_id: str) -> str:
        return self.sign_claims({"sid": session_id}, SESSION_TTL_SECONDS)

    def session_id(self, token: str) -> str | None:
        claims = self.read_claims(token)
        sid = claims.get("sid") if claims else None
        return sid if isinstance(sid, str) else None


# ---- request authentication ------------------------------------------------------------------


def session_token(request: Request) -> tuple[str | None, bool]:
    """(token, came_from_cookie). An Authorization header wins over the cookie."""
    authorization = request.headers.get("authorization") or ""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip(), False
    return request.cookies.get(SESSION_COOKIE), True


class AuthGuard:
    """FastAPI dependencies that resolve the logged-in user from the session. Reads the Auth service's
    `sessions` and `users` tables directly (the shared database allows reads across services)."""

    def __init__(self, signer: TokenSigner, db=None):
        self.signer = signer
        self.db = db

    def lookup(self, token: str | None) -> CurrentUser | None:
        session_id = self.signer.session_id(token) if token else None
        if not session_id or self.db is None:
            return None
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT u.id, u.username, u.is_admin FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.id_hash = ? AND s.expires_at > ? AND u.suspended_at IS NULL",
                (hash_session_id(session_id), time.time()),
            ).fetchone()
        return CurrentUser(id=row["id"], username=row["username"], is_admin=bool(row["is_admin"])) if row else None

    def user_from_request(self, request: Request) -> CurrentUser | None:
        """The logged-in user, without enforcing anything (used for logging)."""
        return self.lookup(session_token(request)[0])

    def _resolve(self, request: Request) -> CurrentUser | None:
        token, from_cookie = session_token(request)
        if token and from_cookie and request.method not in SAFE_METHODS:
            if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing X-Requested-With header")
        return self.lookup(token)

    def required(self, request: Request) -> CurrentUser:
        user = self._resolve(request)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login required")
        return user

    def optional(self, request: Request) -> CurrentUser | None:
        return self._resolve(request)

    def admin(self, request: Request) -> CurrentUser:
        user = self.required(request)
        if not user.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
        return user

    def limited(self, limit: int, window_seconds: int, message: str):
        """A dependency like `required` that also allows each user only `limit` requests per window.
        Each call makes its own counter, so every action gets a separate allowance."""
        limiter = RateLimiter(limit, window_seconds)

        def dependency(request: Request) -> CurrentUser:
            user = self.required(request)
            limiter.take(f"user:{user.id}", message)
            return user

        return dependency


def client_ip(request: Request) -> str:
    # Behind a hosting proxy, run uvicorn with --proxy-headers so this is the visitor's address.
    return request.client.host if request.client else "unknown"


# ---- rate limiting -----------------------------------------------------------------------


class RateLimiter:
    """Counts events per key in a sliding time window (in memory, so per server process)."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def _trim(self, key: str) -> deque[float]:
        events = self._events[key]
        cutoff = time.monotonic() - self.window
        while events and events[0] < cutoff:
            events.popleft()
        return events

    def retry_after(self, key: str) -> int:
        """Seconds until another attempt is allowed, or 0 if one is allowed now."""
        events = self._trim(key)
        if len(events) < self.limit:
            return 0
        return max(1, int(events[0] + self.window - time.monotonic()) + 1)

    def hit(self, key: str) -> None:
        self._trim(key).append(time.monotonic())
        if len(self._events) > 10_000:  # forget keys that have gone quiet, so memory stays bounded
            for stale in [k for k, events in self._events.items() if not events or events[-1] < time.monotonic() - self.window]:
                del self._events[stale]

    def take(self, key: str, message: str = "Too many requests. Try again in a moment.") -> None:
        """Count one request, or refuse it with 429 and a Retry-After header if the key is over its limit."""
        if wait := self.retry_after(key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, message, headers={"Retry-After": str(wait)})
        self.hit(key)

    def reset(self, key: str) -> None:
        self._events.pop(key, None)
