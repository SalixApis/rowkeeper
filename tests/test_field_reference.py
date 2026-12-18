"""The Add a pattern page lists every field. These keep it honest.

The page's reference is copy, so it lives in app/strings.py like all the other
copy — which means it is a second statement of what docs/PATTERN-SPEC.md says.
A second statement drifts unless something checks it, so these tests read the
field names straight out of the spec's own tables and compare.
"""

import re
from pathlib import Path

from app import strings

SPEC = Path(__file__).resolve().parent.parent / "docs" / "PATTERN-SPEC.md"


def spec_fields(heading: str) -> dict[str, bool]:
    """Field name to whether it's required, from the table under a heading.

    The spec marks required fields with a bolded **yes** in the second column,
    and sometimes lists several fields in one row — `designer`, `source`, … —
    which all share that row's answer.
    """
    body = SPEC.read_text(encoding="utf-8").split(f"### {heading}", 1)[1]
    body = body.split("\n### ", 1)[0]

    fields: dict[str, bool] = {}
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) < 2 or set(cells[0]) <= set("-: "):
            continue  # header rule
        names = re.findall(r"`([a-z_]+)`", cells[0])
        for name in names:
            fields[name] = "**yes**" in cells[1]
    return fields


def test_the_page_lists_every_pattern_field_the_spec_defines():
    listed = {name: required for name, required, _ in strings.FIELDS_PATTERN}
    assert listed == spec_fields("Pattern")


def test_the_page_lists_every_section_field_the_spec_defines():
    listed = {name: required for name, required, _ in strings.FIELDS_SECTION}
    assert listed == spec_fields("Sections")


def test_every_field_says_what_it_is():
    """An entry with no explanation is worse than no entry."""
    for name, _, what in (*strings.FIELDS_PATTERN, *strings.FIELDS_SECTION):
        assert what.strip().endswith("."), f"`{name}` needs a written-out line"


def test_the_page_shows_them(client):
    from app import auth

    body = client.get(
        "/patterns/new", headers={auth.JWT_HEADER: client.access.token()}
    ).text
    assert strings.FIELDS_SUMMARY in body
    for name, _, _ in strings.FIELDS_PATTERN:
        assert f"<code>{name}</code>" in body
    for shape, _ in strings.FIELDS_ROW:
        assert f"<code>{shape}</code>" in body
