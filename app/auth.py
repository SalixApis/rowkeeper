"""Identity, by verifying the Cloudflare Access JWT.

Access also sends `Cf-Access-Authenticated-User-Email`, which is easier to read
and must not be trusted: the container network is not a security boundary, so
any container on it can set that header to anything, and it is absent entirely
on requests reaching the container from the host. So we verify the signed
assertion instead and take the email out of that.

Missing or unverifiable means denied. There is still no login page.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

import jwt
from jwt import PyJWKSet

JWT_HEADER = "Cf-Access-Jwt-Assertion"
JWT_COOKIE = "CF_Authorization"
CERTS_SUFFIX = "/cdn-cgi/access/certs"

# How long to wait before hitting the certs endpoint again after a miss, so a
# stream of junk tokens can't turn into a stream of outbound requests.
MIN_REFETCH_SECONDS = 60


class AuthError(Exception):
    """The request carries no usable identity."""


def _settings() -> tuple[str, str, str | None]:
    """Read config at call time so tests and restarts both see changes."""
    return (
        os.environ.get("ROWKEEPER_ACCESS_AUD", "").strip(),
        os.environ.get("ROWKEEPER_ACCESS_CERTS_URL", "").strip(),
        os.environ.get("ROWKEEPER_DEV_USER"),
    )


_lock = threading.Lock()
_cache: dict[str, object] = {"keys": None, "fetched_at": 0.0}


def _fetch_jwks(certs_url: str) -> dict:
    with urllib.request.urlopen(certs_url, timeout=5) as response:  # noqa: S310
        return json.loads(response.read())


def _signing_key(token: str, certs_url: str):
    """Find the key this token was signed with.

    Access serves two keys and rotates them, so nothing is pinned: on an
    unknown key id we re-fetch once and look again.
    """
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except jwt.PyJWTError as exc:
        raise AuthError("Malformed token.") from exc
    if not kid:
        raise AuthError("Token has no key id.")

    with _lock:
        keys = _cache["keys"]
        age = time.monotonic() - float(_cache["fetched_at"])  # type: ignore[arg-type]
        stale = keys is None or age > MIN_REFETCH_SECONDS

        for attempt in range(2):
            if keys is not None:
                for key in keys:  # type: ignore[union-attr]
                    if key.key_id == kid:
                        return key.key
            if attempt == 0 and stale:
                try:
                    keys = PyJWKSet.from_dict(_fetch_jwks(certs_url)).keys
                except Exception as exc:  # network, JSON, or malformed JWKS
                    raise AuthError("Could not reach the Access certs endpoint.") from exc
                _cache["keys"] = keys
                _cache["fetched_at"] = time.monotonic()
            else:
                break

    raise AuthError("Token was signed with an unknown key.")


def _token_from(request) -> str | None:
    return request.headers.get(JWT_HEADER) or request.cookies.get(JWT_COOKIE)


def authenticated_email(request) -> str:
    """The verified email address, or raise AuthError."""
    aud, certs_url, dev_user = _settings()

    if dev_user:
        # Local development only. Documented in .env.example as something that
        # must never be set in production.
        return dev_user.strip().lower()

    if not aud or not certs_url:
        raise AuthError("Access is not configured.")

    token = _token_from(request)
    if not token:
        raise AuthError("No Access assertion on the request.")

    issuer = certs_url[: -len(CERTS_SUFFIX)] if certs_url.endswith(CERTS_SUFFIX) else None

    try:
        claims = jwt.decode(
            token,
            key=_signing_key(token, certs_url),
            algorithms=["RS256"],
            audience=aud,
            issuer=issuer,
            options={"require": ["exp", "iat", "aud"], "verify_nbf": True},
        )
    except jwt.PyJWTError as exc:
        raise AuthError(f"Token rejected: {exc}") from exc

    # Access only populates email (and sometimes name). There is no
    # preferred_username, no email_verified and no groups.
    email = (claims.get("email") or "").strip().lower()
    if not email:
        raise AuthError("Token carries no email.")
    return email


def reset_cache() -> None:
    """Drop the cached signing keys. For tests and for key-rotation drills."""
    with _lock:
        _cache["keys"] = None
        _cache["fetched_at"] = 0.0
