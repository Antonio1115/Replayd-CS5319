import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$", 1)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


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
    """HMAC-signed login tokens, checked by the server on every request."""

    def __init__(self, secret: str, ttl_seconds: int = 7 * 24 * 3600):
        self._secret = secret.encode()
        self._ttl = ttl_seconds

    def _sign(self, body: str) -> str:
        return _b64encode(hmac.new(self._secret, body.encode(), hashlib.sha256).digest())

    def sign_claims(self, claims: dict, ttl_seconds: int) -> str:
        """Sign a small payload that expires, e.g. the 'state' that ties a Last.fm sign-in back to a
        Replayd user. These never contain "uid"/"usr", so they can't be used as login tokens."""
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

    def issue(self, user: CurrentUser) -> str:
        claims = {"uid": user.id, "usr": user.username, "adm": user.is_admin, "exp": int(time.time()) + self._ttl}
        body = _b64encode(json.dumps(claims).encode())
        return f"{body}.{self._sign(body)}"

    def verify(self, token: str) -> CurrentUser | None:
        body, _, signature = token.partition(".")
        if not signature or not hmac.compare_digest(signature, self._sign(body)):
            return None
        try:
            claims = json.loads(_b64decode(body))
            if claims["exp"] < time.time():
                return None
            return CurrentUser(
                id=int(claims["uid"]), username=str(claims["usr"]), is_admin=claims.get("adm") is True
            )
        except (ValueError, KeyError, TypeError):
            return None


class AuthGuard:
    def __init__(self, signer: TokenSigner):
        self.signer = signer

    def _resolve(self, authorization: str | None) -> CurrentUser | None:
        if not authorization:
            return None
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        return self.signer.verify(token.strip())

    def required(self, authorization: str | None = Header(default=None)) -> CurrentUser:
        user = self._resolve(authorization)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login required")
        return user

    def optional(self, authorization: str | None = Header(default=None)) -> CurrentUser | None:
        return self._resolve(authorization)

    def admin(self, authorization: str | None = Header(default=None)) -> CurrentUser:
        user = self.required(authorization)
        if not user.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
        return user
