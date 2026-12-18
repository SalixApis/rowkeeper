"""Tests for the tracker itself: advancing, frogging, and persistence."""

import re

from app import auth

SHAWL = "bernat-knit-triangle-shawl"


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


def advance(client, direction="next", who="knitter@example.com"):
    return client.post(
        f"/p/{SHAWL}/advance", data={"direction": direction}, headers=as_user(client, who)
    )


def view(client, who="knitter@example.com"):
    return client.get(f"/p/{SHAWL}", headers=as_user(client, who))


def test_pattern_list_shows_the_shawl(client):
    r = client.get("/", headers=as_user(client))
    assert r.status_code == 200
    assert "Knit Triangle Shawl" in r.text
    assert "Not started" in r.text


def test_pattern_list_shows_the_row_you_are_on(client):
    """Regression: the list rendered an empty 'Row ' when progress existed."""
    advance(client)
    advance(client)
    body = client.get("/", headers=as_user(client)).text
    assert "Row 3" in body
    assert "Not started" not in body


def shown(response) -> str:
    """The page with its tags removed.

    The current row is assembled from segments so known abbreviations can be
    tapped, which means the row text is no longer one contiguous string in the
    HTML. What a knitter reads is still exactly the row, so that is what these
    assert.
    """
    return re.sub(r"<[^>]+>", "", response.text)


def test_opens_on_row_one(client):
    r = view(client)
    assert r.status_code == 200
    assert "Row 1" in r.text
    assert "Kfb. K1." in shown(r)


def test_row_complete_advances(client):
    advance(client)
    r = view(client)
    assert "Row 2" in r.text
    assert "K2. Kfb." in shown(r)


def test_progress_survives_and_follows_the_user(client):
    for _ in range(4):
        advance(client)
    # Same person, "different device": a fresh token, no shared cookies.
    assert "Row 5" in view(client).text


def test_progress_is_per_person(client):
    advance(client, who="one@example.com")
    advance(client, who="one@example.com")
    assert "Row 1" in view(client, who="two@example.com").text


def test_email_case_does_not_split_progress(client):
    advance(client, who="Knitter@Example.com")
    assert "Row 2" in view(client, who="knitter@example.com").text


def test_the_endless_repeat_shows_its_stopping_condition(client):
    for _ in range(13):
        advance(client)
    body = view(client).text
    assert "Row 14" in body
    assert "Knit to last st. Kfb." in body
    assert "70" in body  # "Repeating until ... measures 70\" [178 cm]"


def test_a_plain_form_post_lands_on_the_real_page(client):
    """Regression: without htmx the browser posts normally and used to get a
    bare fragment with no shell, no styling and no way back."""
    r = client.post(
        f"/p/{SHAWL}/advance", data={"direction": "next"},
        headers=as_user(client), follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == f"/p/{SHAWL}"

    page = client.get(f"/p/{SHAWL}", headers=as_user(client))
    assert "Row 2" in page.text
    assert "<html" in page.text  # a whole page, not a fragment


def test_an_htmx_request_gets_the_fragment(client):
    headers = {**as_user(client), "HX-Request": "true"}
    r = client.post(f"/p/{SHAWL}/advance", data={"direction": "next"}, headers=headers)
    assert r.status_code == 200
    assert "Row 2" in r.text
    assert "<html" not in r.text


def test_the_app_works_with_no_javascript_at_all(client):
    """Tap through four rows the way a browser without htmx would."""
    for _ in range(4):
        client.post(
            f"/p/{SHAWL}/advance", data={"direction": "next"}, headers=as_user(client)
        )
    assert "Row 5" in view(client).text


def test_going_back_a_row(client):
    advance(client)
    advance(client)
    assert "Row 2" in advance(client, direction="back").text


def test_cannot_go_back_before_row_one(client):
    assert "Row 1" in advance(client, direction="back").text
    assert "Row 1" in view(client).text


def test_reset_returns_to_row_one(client):
    for _ in range(6):
        advance(client)
    client.post(f"/p/{SHAWL}/reset", headers=as_user(client), follow_redirects=False)
    assert "Row 1" in view(client).text


def test_unknown_pattern_is_a_404(client):
    assert client.get("/p/nope", headers=as_user(client)).status_code == 404


def test_healthz_needs_no_identity(client):
    """The container healthcheck runs without an Access assertion."""
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["patterns"] >= 1


ESCAPING_YAML = """
spec: 1
id: escaping-test
name: Escaping Test
glossary:
  K1: Knit one stitch.
sections:
  - id: only
    rows:
      - "K1. Work <b>loosely</b> & evenly."
"""


def test_a_term_in_the_current_row_is_tappable(client):
    body = view(client).text
    assert f'hx-get="/p/{SHAWL}/term/Kfb"' in body


def test_the_coming_up_list_leaves_terms_alone(client):
    """One tap target at a time — upcoming rows stay plain text."""
    body = view(client).text
    assert body.count(f'hx-get="/p/{SHAWL}/term/Kfb"') == 1


def test_prose_around_a_term_is_still_escaped(client):
    """The instruction is assembled from segments now, not emitted whole, so
    the escaping has to be checked rather than assumed."""
    client.post(
        "/patterns/new", data={"text": ESCAPING_YAML}, headers=as_user(client)
    )
    body = client.get("/p/escaping-test", headers=as_user(client)).text
    assert "&lt;b&gt;loosely&lt;/b&gt;" in body
    assert "<b>loosely</b>" not in body
    assert "&amp; evenly" in body
    assert 'hx-get="/p/escaping-test/term/K1"' in body


def test_tapping_a_term_returns_its_definition(client):
    r = client.get(f"/p/{SHAWL}/term/K2tog", headers=as_user(client))
    assert r.status_code == 200
    assert "K2tog" in r.text
    assert "one fewer stitch" in r.text


def test_a_term_is_found_whatever_case_the_url_uses(client):
    r = client.get(f"/p/{SHAWL}/term/k2tog", headers=as_user(client))
    assert "K2tog" in r.text


def test_an_unknown_term_gives_an_empty_toast(client):
    """Only reachable by hand-editing the URL, and how the toast is dismissed."""
    r = client.get(f"/p/{SHAWL}/term/ssk", headers=as_user(client))
    assert r.status_code == 200
    assert r.text.strip() == ""


def test_a_term_still_needs_a_signed_in_user(client):
    assert client.get(f"/p/{SHAWL}/term/K2tog").status_code == 403


def test_an_unknown_pattern_has_no_terms(client):
    r = client.get("/p/nope/term/K2tog", headers=as_user(client))
    assert r.status_code == 404
