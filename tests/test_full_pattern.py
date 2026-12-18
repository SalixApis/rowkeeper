"""The whole pattern written out, for reading rather than tracking.

The interesting part is numbering. A repeat block ends when the knitting is
long enough, so rows after it have no knowable number — the page must say so
rather than print one that will be wrong.
"""

from app import auth, strings
from app.patterns import EXAMPLES_DIR, load_all, parse_yaml
from app.steps import OutlineRepeat, OutlineRow

SHAWL = "bernat-knit-triangle-shawl"

TWO_SECTIONS = """
spec: 1
id: two-pieces
name: Two Pieces
sections:
  - id: brim
    name: Brim
    rows:
      - text: "Cast on 80 sts."
        stitches: 80
      - repeat:
          until: 'the brim measures 2" [5 cm]'
          rows:
            - "*K2. P2. Rep from * around."
      - "Knit one round."
    finish: Break yarn.
  - id: body
    name: Body
    rows:
      - "Knit every st."
"""


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


def outline_of(yaml_text, section=0):
    return parse_yaml(yaml_text).sections[section].for_size(None).outline()


def test_rows_before_a_repeat_are_numbered():
    entries = outline_of(TWO_SECTIONS)
    assert isinstance(entries[0], OutlineRow)
    assert entries[0].number == 1


def test_a_repeat_block_comes_through_as_a_block_with_its_condition():
    entries = outline_of(TWO_SECTIONS)
    block = entries[1]
    assert isinstance(block, OutlineRepeat)
    assert block.until == 'the brim measures 2" [5 cm]'
    assert [r.row.text for r in block.rows] == ["*K2. P2. Rep from * around."]


def test_rows_inside_a_repeat_have_no_absolute_number():
    block = outline_of(TWO_SECTIONS)[1]
    assert all(r.number is None for r in block.rows)


def test_rows_after_a_repeat_have_no_number_either():
    """There is no honest number for "the row after you stop repeating"."""
    after = outline_of(TWO_SECTIONS)[2]
    assert isinstance(after, OutlineRow)
    assert after.number is None
    assert after.row.text == "Knit one round."


def test_a_section_with_no_repeat_is_numbered_all_the_way_through():
    numbers = [entry.number for entry in outline_of(TWO_SECTIONS, section=1)]
    assert numbers == [1]


def test_the_outline_covers_every_row_of_the_example():
    section = load_all(EXAMPLES_DIR)[SHAWL].sections[0].for_size(None)
    entries = section.outline()
    written = sum(
        len(entry.rows) if isinstance(entry, OutlineRepeat) else 1 for entry in entries
    )
    # 11 plain rows, then the trailing repeat folded into a block of 2.
    assert written == 13


def test_the_page_lists_the_rows(client):
    r = client.get(f"/p/{SHAWL}/full", headers=as_user(client))
    assert r.status_code == 200
    assert "Kfb. K1." in r.text
    assert "K2. Kfb." in r.text
    assert "Kfb. K2tog. K1." in r.text


def test_the_page_says_what_the_repeat_waits_for(client):
    body = client.get(f"/p/{SHAWL}/full", headers=as_user(client)).text
    assert "70" in body  # 'until work ... measures 70" [178 cm]'
    # Not the whole string: its apostrophes come back as &#39; once escaped.
    assert "Rows after a repeat have no number" in body


def test_the_page_marks_where_you_are(client):
    for _ in range(3):
        client.post(f"/p/{SHAWL}/advance", data={"direction": "next"}, headers=as_user(client))
    body = client.get(f"/p/{SHAWL}/full", headers=as_user(client)).text
    assert body.count(strings.FULL_PATTERN_HERE) == 1
    assert "is-here" in body


def test_reading_the_whole_pattern_does_not_move_your_place(client):
    client.post(f"/p/{SHAWL}/advance", data={"direction": "next"}, headers=as_user(client))
    client.get(f"/p/{SHAWL}/full", headers=as_user(client))
    assert "Row 2" in client.get(f"/p/{SHAWL}", headers=as_user(client)).text


def test_the_tracker_links_to_it(client):
    body = client.get(f"/p/{SHAWL}", headers=as_user(client)).text
    assert f'href="/p/{SHAWL}/full"' in body
    assert strings.FULL_PATTERN in body


def test_it_needs_a_signed_in_user(client):
    assert client.get(f"/p/{SHAWL}/full").status_code == 403


def test_an_unknown_pattern_is_a_404(client):
    assert client.get("/p/nope/full", headers=as_user(client)).status_code == 404
