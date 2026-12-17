"""Shared fixtures: a fake Cloudflare Access that signs real JWTs.

The tests mint tokens with a throwaway RSA key and serve a matching JWKS, so
the verification path in app/auth.py is exercised for real rather than mocked.
"""

from __future__ import annotations

import importlib
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

AUD = "test-aud-tag"
TEAM = "https://example-team.cloudflareaccess.com"
CERTS_URL = f"{TEAM}/cdn-cgi/access/certs"


def _jwk(private_key, kid: str) -> dict:
    """Public half of a key, in the JWKS shape Access serves."""
    data = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    data.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return data


class FakeAccess:
    """Two signing keys, like the real certs endpoint, and a token minter."""

    def __init__(self) -> None:
        self.keys = {
            "kid-a": rsa.generate_private_key(public_exponent=65537, key_size=2048),
            "kid-b": rsa.generate_private_key(public_exponent=65537, key_size=2048),
        }
        self.published = ["kid-a", "kid-b"]
        self.fetches = 0

    def jwks(self) -> dict:
        self.fetches += 1
        return {"keys": [_jwk(self.keys[k], k) for k in self.published]}

    def token(
        self,
        email: str = "knitter@example.com",
        *,
        kid: str = "kid-a",
        aud: str | list[str] = AUD,
        issuer: str = TEAM,
        expires_in: int = 3600,
        not_before: int = 0,
        claims: dict | None = None,
    ) -> str:
        now = int(time.time())
        payload = {
            "email": email,
            "aud": aud,
            "iss": issuer,
            "iat": now,
            "exp": now + expires_in,
            "nbf": now + not_before,
            "sub": "abc123",
        }
        payload.update(claims or {})
        return jwt.encode(
            payload, self.keys[kid], algorithm="RS256", headers={"kid": kid}
        )


@pytest.fixture(autouse=True)
def _sandbox_pattern_dir(tmp_path, monkeypatch):
    """Keep every test off the real /data volume.

    The default pattern dir is absolute, and lifespan seeds it on startup, so a
    test that builds an app without setting this writes outside tmp_path (or
    fails outright on a runner where /data is not writable).
    """
    monkeypatch.setenv("ROWKEEPER_PATTERN_DIR", str(tmp_path / "patterns"))


@pytest.fixture()
def access(monkeypatch):
    from app import auth

    fake = FakeAccess()
    monkeypatch.setattr(auth, "_fetch_jwks", lambda url: fake.jwks())
    auth.reset_cache()
    yield fake
    auth.reset_cache()


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ROWKEEPER_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("ROWKEEPER_PATTERN_DIR", str(tmp_path / "patterns"))
    monkeypatch.setenv("ROWKEEPER_ACCESS_AUD", AUD)
    monkeypatch.setenv("ROWKEEPER_ACCESS_CERTS_URL", CERTS_URL)
    monkeypatch.delenv("ROWKEEPER_DEV_USER", raising=False)

    from app import db, main

    importlib.reload(db)
    importlib.reload(main)
    return main


@pytest.fixture()
def client(app_env, access):
    with TestClient(app_env.app) as c:
        c.access = access
        yield c
