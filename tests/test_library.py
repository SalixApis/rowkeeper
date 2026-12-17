"""Tests for patterns as data: seeding, reloading, and the upload path."""

from __future__ import annotations

import pytest

from app import auth
from app.patterns import Library, PatternError

GOOD = """
id: scarf
name: Plain Scarf
sections:
  - id: main
    rows:
      - "K2. P2."
      - "Knit to end."
    repeat:
      from_row: 1
      to_row: 2
      until: it is long enough
"""


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


def post_pattern(client, text=GOOD, replace=False, files=None):
    data = {"text": text}
    if replace:
        data["replace"] = "true"
    return client.post(
        "/patterns/new",
        data=data,
        files=files,
        headers=as_user(client),
        follow_redirects=False,
    )


# ------------------------------------------------------------------ the dir

def test_the_example_is_seeded_into_an_empty_directory(tmp_path):
    library = Library(tmp_path / "patterns")
    library.seed_if_empty()
    assert "bernat-knit-triangle-shawl" in library.all()


def test_a_deleted_example_stays_deleted(tmp_path):
    """Seeding is a one-off, not something that keeps putting the file back."""
    library = Library(tmp_path / "patterns")
    library.seed_if_empty()
    for path in library.directory.glob("*.yaml"):
        path.unlink()
    library.seed_if_empty()
    assert library.all() == {}


def test_a_new_file_is_picked_up_without_a_restart(tmp_path):
    library = Library(tmp_path / "patterns")
    library.seed_if_empty()
    assert "scarf" not in library.all()

    (library.directory / "scarf.yaml").write_text(GOOD, encoding="utf-8")
    assert "scarf" in library.all()


def test_one_broken_file_does_not_hide_the_others(tmp_path):
    library = Library(tmp_path / "patterns")
    library.seed_if_empty()
    (library.directory / "broken.yaml").write_text("id: [unclosed\n", encoding="utf-8")
    assert "bernat-knit-triangle-shawl" in library.all()


def test_missing_directory_is_not_a_crash(tmp_path):
    library = Library(tmp_path / "never-created")
    assert library.all() == {}


# --------------------------------------------------------------- validation

@pytest.mark.parametrize(
    "text, expected",
    [
        ("", "mapping"),
        ("just a string", "mapping"),
        ("name: No Id\nsections: [{id: a, rows: [x]}]", "id"),
        ("id: a-b\nname: X", "sections"),
        ("id: a-b\nname: X\nsections: []", "sections"),
        ("id: a-b\nname: X\nsections: {not: a list}", "non-empty list"),
        ("id: a-b\nname: X\nsections: [{id: s}]", "rows"),
        ("id: UPPER\nname: X\nsections: [{id: s, rows: [x]}]", "lowercase"),
        ("id: a b\nname: X\nsections: [{id: s, rows: [x]}]", "lowercase"),
        ("id: [1,2]\nname: X\nsections: [{id: s, rows: [x]}]", "lowercase"),
        ("id: a-b\nname: X\nsections: [{id: s, rows: [x], repeat: {from_row: 1}}]", "to_row"),
    ],
)
def test_bad_patterns_are_rejected_with_a_readable_reason(tmp_path, text, expected):
    library = Library(tmp_path / "patterns")
    with pytest.raises(PatternError) as exc:
        library.save(text)
    assert expected in str(exc.value)


def test_a_repeat_pointing_past_the_rows_is_rejected(tmp_path):
    library = Library(tmp_path / "patterns")
    text = (
        "id: a-b\nname: X\nsections:\n  - id: s\n    rows: ['one']\n"
        "    repeat: {from_row: 1, to_row: 9, until: forever}\n"
    )
    with pytest.raises(PatternError, match="rows that exist"):
        library.save(text)


def test_an_oversized_file_is_rejected(tmp_path):
    library = Library(tmp_path / "patterns")
    with pytest.raises(PatternError, match="too big"):
        library.save("id: a-b\nname: X\n# " + "x" * 300_000)


def test_nothing_is_written_when_validation_fails(tmp_path):
    library = Library(tmp_path / "patterns")
    library.directory.mkdir(parents=True)
    with pytest.raises(PatternError):
        library.save("nope")
    assert list(library.directory.glob("*.yaml")) == []


def test_a_crafted_id_cannot_escape_the_directory(tmp_path):
    """The id becomes the filename, so traversal has to be impossible."""
    library = Library(tmp_path / "patterns")
    for nasty in ("../../etc/passwd", "..", "a/b", "a\\b", ".ssh/authorized_keys"):
        with pytest.raises(PatternError):
            library.save(f"id: '{nasty}'\nname: X\nsections: [{{id: s, rows: [x]}}]")
    assert not (tmp_path / "etc").exists()


# ------------------------------------------------------------- the web form

def test_the_example_on_the_page_is_a_real_pattern(client):
    """Whatever the Add a pattern page shows must actually load. Otherwise the
    first thing anyone copies is something the decoder refuses."""
    import html as html_mod
    import re

    from app.patterns import SPEC_VERSION, parse_yaml

    page = client.get("/patterns/new", headers=as_user(client)).text
    block = re.search(r"<pre><code>(.*?)</code></pre>", page, re.S)
    assert block, "the Add a pattern page should show an example"

    pattern = parse_yaml(html_mod.unescape(block.group(1)))
    assert pattern.spec == SPEC_VERSION
    assert pattern.sections


def test_the_placeholder_is_also_a_real_pattern(client):
    """The empty-textarea hint is a pattern too — it must not teach a shape
    that gets refused."""
    import html as html_mod
    import re

    from app.patterns import parse_yaml

    page = client.get("/patterns/new", headers=as_user(client)).text
    placeholder = re.search(r'placeholder="(.*?)"', page, re.S)
    assert placeholder
    text = html_mod.unescape(placeholder.group(1))
    assert text.startswith("spec:")
    assert parse_yaml(text).id == "my-scarf"


def test_the_page_states_the_spec_version_it_reads(client):
    from app.patterns import SPEC_VERSION

    page = client.get("/patterns/new", headers=as_user(client)).text
    assert f"pattern spec v{SPEC_VERSION}" in page


def test_the_form_needs_an_identity(client):
    assert client.get("/patterns/new").status_code == 403
    assert client.post("/patterns/new", data={"text": GOOD}).status_code == 403


def test_pasting_a_pattern_saves_it_and_opens_it(client):
    r = post_pattern(client)
    assert r.status_code == 303
    assert r.headers["location"] == "/p/scarf"
    assert "K2. P2." in client.get("/p/scarf", headers=as_user(client)).text


def test_uploading_a_file_saves_it(client):
    r = post_pattern(
        client, text="", files={"file": ("scarf.yaml", GOOD.encode(), "text/yaml")}
    )
    assert r.status_code == 303
    assert client.get("/p/scarf", headers=as_user(client)).status_code == 200


def test_a_binary_upload_is_rejected_kindly(client):
    r = post_pattern(
        client, text="", files={"file": ("scarf.pdf", b"\x89PNG\x00\xff", "application/pdf")}
    )
    assert r.status_code == 422
    assert "isn&#39;t text" in r.text or "isn't text" in r.text


def test_an_empty_submission_is_rejected(client):
    r = post_pattern(client, text="   ")
    assert r.status_code == 422
    assert "Paste a pattern" in r.text


def test_an_invalid_pattern_comes_back_with_the_text_intact(client):
    r = post_pattern(client, text="id: a-b\nname: X\n")
    assert r.status_code == 422
    assert "sections" in r.text
    assert "name: X" in r.text  # what they typed is still in the textarea


def test_saving_over_an_existing_pattern_needs_the_replace_box(client):
    assert post_pattern(client).status_code == 303
    r = post_pattern(client)
    assert r.status_code == 422
    assert "already here" in r.text
    assert post_pattern(client, replace=True).status_code == 303


def test_replacing_a_pattern_keeps_everyone_on_their_row(client):
    post_pattern(client)
    client.post("/p/scarf/advance", data={"direction": "next"}, headers=as_user(client))

    updated = GOOD.replace("Plain Scarf", "Plain Scarf v2")
    assert post_pattern(client, text=updated, replace=True).status_code == 303

    body = client.get("/p/scarf", headers=as_user(client)).text
    assert "Plain Scarf v2" in body
    assert "Row 2" in body
