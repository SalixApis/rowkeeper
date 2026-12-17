"""Tests for pattern spec versioning.

The format will change. A file from a different spec must be refused with an
explanation — never crash, and never be read confidently under the wrong
rules. See docs/PATTERN-SPEC.md.
"""

from __future__ import annotations

import pytest

from app import auth
from app.patterns import (
    EXAMPLES_DIR,
    OLDEST_READABLE_SPEC,
    SPEC_VERSION,
    Library,
    PatternError,
    load_all,
    parse_yaml,
)

BODY = "id: scarf\nname: Scarf\nsections: [{id: m, rows: ['K2. P2.']}]\n"


def with_spec(value) -> str:
    return f"spec: {value}\n{BODY}"


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


# -------------------------------------------------------------- the current

def test_the_current_spec_loads():
    assert parse_yaml(with_spec(SPEC_VERSION)).spec == SPEC_VERSION


def test_a_file_with_no_spec_is_assumed_to_be_version_one():
    """Every file written before the field existed is v1 by definition."""
    assert parse_yaml(BODY).spec == 1


def test_the_bundled_example_declares_its_spec():
    pattern = load_all(EXAMPLES_DIR)["bernat-knit-triangle-shawl"]
    assert pattern.spec == SPEC_VERSION


# ------------------------------------------------------------- the mismatch

def test_a_newer_spec_is_refused_with_an_apology():
    with pytest.raises(PatternError) as exc:
        parse_yaml(with_spec(SPEC_VERSION + 1))
    message = str(exc.value)
    assert "Sorry" in message
    assert f"v{SPEC_VERSION + 1}" in message      # what the file wants
    assert f"up to v{SPEC_VERSION}" in message    # what we can do
    assert "Update Rowkeeper" in message          # what to do about it


def test_an_older_spec_is_refused_with_what_to_do():
    with pytest.raises(PatternError) as exc:
        parse_yaml(with_spec(OLDEST_READABLE_SPEC - 1))
    message = str(exc.value)
    assert "Sorry" in message
    assert "needs converting" in message
    assert "PATTERN-SPEC.md" in message


@pytest.mark.parametrize("value", ["banana", "1.5", "[]", "true", "''"])
def test_a_spec_that_is_not_a_number_is_refused(value):
    with pytest.raises(PatternError, match="whole number"):
        parse_yaml(with_spec(value))


def test_the_version_is_checked_before_anything_else():
    """A newer file may look valid field by field and mean something else, so
    the spec error must win over the content error."""
    broken_and_newer = f"spec: {SPEC_VERSION + 1}\nid: x\n"  # no name, no sections
    with pytest.raises(PatternError, match="Sorry"):
        parse_yaml(broken_and_newer)


# ------------------------------------------------------- loading from disk

def test_a_mismatched_file_on_disk_is_skipped_not_fatal(tmp_path, capsys):
    """One unreadable file must not hide the patterns that do load."""
    (tmp_path / "good.yaml").write_text(with_spec(SPEC_VERSION), encoding="utf-8")
    (tmp_path / "future.yaml").write_text(
        f"spec: {SPEC_VERSION + 1}\nid: future\nname: F\n"
        "sections: [{id: m, rows: ['x']}]\n",
        encoding="utf-8",
    )

    patterns = load_all(tmp_path)
    assert "scarf" in patterns
    assert "future" not in patterns


def test_the_log_says_why_a_file_was_skipped(tmp_path, capsys):
    (tmp_path / "future.yaml").write_text(with_spec(SPEC_VERSION + 1), encoding="utf-8")
    load_all(tmp_path)
    logged = capsys.readouterr().out
    assert "future.yaml" in logged
    assert "pattern spec" in logged  # not just "skipped", but why


# ------------------------------------------------------------- the web form

def test_uploading_a_newer_spec_shows_the_apology(client):
    r = client.post(
        "/patterns/new",
        data={"text": with_spec(SPEC_VERSION + 1)},
        headers=as_user(client),
        follow_redirects=False,
    )
    assert r.status_code == 422
    assert "Sorry" in r.text
    assert "Update Rowkeeper" in r.text


def test_nothing_is_written_when_the_spec_is_wrong(tmp_path):
    library = Library(tmp_path / "patterns")
    library.directory.mkdir(parents=True)
    with pytest.raises(PatternError):
        library.save(with_spec(SPEC_VERSION + 1))
    assert list(library.directory.glob("*.yaml")) == []
