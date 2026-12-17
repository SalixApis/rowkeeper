"""Tests for Access JWT verification.

The point of these is that the app fails *closed*. The container network is not
a security boundary, so anything that isn't a verifiable assertion must be a
403 — including a forged email header, which is the trap we fell into first.
"""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from app import auth

from .conftest import AUD, CERTS_URL, TEAM

EMAIL_HEADER = "Cf-Access-Authenticated-User-Email"


def get(client, token: str | None = None, *, cookie: bool = False, headers=None):
    headers = dict(headers or {})
    if token and not cookie:
        headers[auth.JWT_HEADER] = token
    if token and cookie:
        client.cookies.set(auth.JWT_COOKIE, token)
    try:
        return client.get("/", headers=headers)
    finally:
        client.cookies.clear()


# ---------------------------------------------------------------- happy path

def test_valid_assertion_is_accepted(client):
    assert get(client, client.access.token()).status_code == 200


def test_assertion_in_the_cookie_is_accepted(client):
    # Access sets CF_Authorization as well as the header.
    assert get(client, client.access.token(), cookie=True).status_code == 200


def test_email_comes_from_the_token_not_the_header(client):
    """A forged header must not override the verified identity."""
    token = client.access.token(email="real@example.com")
    client.post(
        "/p/bernat-knit-triangle-shawl/advance",
        data={"direction": "next"},
        headers={auth.JWT_HEADER: token, EMAIL_HEADER: "attacker@example.com"},
    )
    # The advance landed on the real user, so the attacker's view is untouched.
    attacker = client.access.token(email="attacker@example.com")
    body = client.get("/p/bernat-knit-triangle-shawl", headers={auth.JWT_HEADER: attacker}).text
    assert "Row 1" in body

    real = client.access.token(email="real@example.com")
    body = client.get("/p/bernat-knit-triangle-shawl", headers={auth.JWT_HEADER: real}).text
    assert "Row 2" in body


# ------------------------------------------------------------- failing closed

def test_no_assertion_is_denied(client):
    assert get(client).status_code == 403


def test_forged_email_header_alone_is_denied(client):
    """The exact attack the container network allows."""
    r = get(client, headers={EMAIL_HEADER: "attacker@example.com"})
    assert r.status_code == 403


def test_token_signed_by_a_stranger_is_denied(client):
    from cryptography.hazmat.primitives.asymmetric import rsa
    import jwt as pyjwt
    import time

    attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = pyjwt.encode(
        {"email": "a@example.com", "aud": AUD, "iss": TEAM, "iat": now, "exp": now + 600},
        attacker_key,
        algorithm="RS256",
        headers={"kid": "kid-a"},  # claims a real key id, wrong signature
    )
    assert get(client, token).status_code == 403


def test_expired_token_is_denied(client):
    assert get(client, client.access.token(expires_in=-10)).status_code == 403


def test_not_yet_valid_token_is_denied(client):
    assert get(client, client.access.token(not_before=600)).status_code == 403


def test_token_for_another_app_is_denied(client):
    assert get(client, client.access.token(aud="some-other-app")).status_code == 403


def test_token_from_another_team_is_denied(client):
    token = client.access.token(issuer="https://someoneelse.cloudflareaccess.com")
    assert get(client, token).status_code == 403


def test_token_without_an_email_is_denied(client):
    assert get(client, client.access.token(email="")).status_code == 403


def test_unsigned_token_is_denied(client):
    import jwt as pyjwt

    token = pyjwt.encode({"email": "a@example.com", "aud": AUD}, key="", algorithm="none")
    assert get(client, token).status_code == 403


def test_garbage_token_is_denied(client):
    assert get(client, "not-a-jwt").status_code == 403


def test_unconfigured_access_denies_everything(app_env, access, monkeypatch):
    """A deploy that forgets the AUD must not serve, not serve everyone."""
    monkeypatch.delenv("ROWKEEPER_ACCESS_AUD", raising=False)
    with TestClient(app_env.app) as c:
        assert c.get("/", headers={auth.JWT_HEADER: access.token()}).status_code == 403


# -------------------------------------------------------------- key rotation

def test_either_published_key_works(client):
    assert get(client, client.access.token(kid="kid-a")).status_code == 200
    assert get(client, client.access.token(kid="kid-b")).status_code == 200


def test_a_rotated_in_key_is_picked_up_without_a_restart(client):
    from cryptography.hazmat.primitives.asymmetric import rsa

    get(client, client.access.token())  # warm the cache with kid-a and kid-b

    # Access rotates: a brand new key appears at the certs endpoint.
    client.access.keys["kid-c"] = rsa.generate_private_key(
        public_exponent=65537, key_size=2048
    )
    client.access.published = ["kid-b", "kid-c"]
    auth.reset_cache()  # stands in for the refetch window having elapsed

    assert get(client, client.access.token(kid="kid-c")).status_code == 200


def test_unknown_key_does_not_refetch_on_every_request(client):
    """Junk tokens must not become a stream of outbound requests."""
    get(client, client.access.token())
    before = client.access.fetches
    for _ in range(5):
        get(client, client.access.token(kid="kid-b"))
    assert client.access.fetches == before


# ------------------------------------------------------------------ dev mode

def test_dev_user_bypasses_verification(tmp_path, monkeypatch):
    """Local development convenience. Documented as production-forbidden."""
    monkeypatch.setenv("ROWKEEPER_DB", str(tmp_path / "dev.db"))
    monkeypatch.setenv("ROWKEEPER_DEV_USER", "Me@Example.com")
    monkeypatch.delenv("ROWKEEPER_ACCESS_AUD", raising=False)

    from app import db, main

    importlib.reload(db)
    importlib.reload(main)
    with TestClient(main.app) as c:
        assert c.get("/").status_code == 200
