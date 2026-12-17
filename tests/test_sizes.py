"""Tests for multi-size patterns and stitch-count checkpoints.

Modelled on the V-Neck Cable Cardigan, where the smallest size has fewer
decrease rows than the largest — so sizes change row *counts*, not just the
numbers inside a row.
"""

from __future__ import annotations

import pytest

from app import auth
from app.patterns import Library, PatternError, parse_yaml

CARDIGAN = """
id: cardigan
name: Cable Cardigan
sizes: ["XS/S", "M", "L"]
sections:
  - id: ribbing
    name: Ribbing
    rows:
      - "K1. *P1. K1. Rep from * to end."
      - "P1. *K1. P1. Rep from * to end."
  - id: back
    name: Back
    rows:
      "XS/S":
        - text: "Cast on 85 sts."
          stitches: 85
        - "Dec 1 st each end."
      "M":
        - text: "Cast on 93 sts."
          stitches: 93
        - "Dec 1 st each end."
        - "Dec 1 st each end."
      "L":
        - text: "Cast on 101 sts."
          stitches: 101
        - "Dec 1 st each end."
        - "Dec 1 st each end."
        - "Dec 1 st each end."
"""


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


def add_cardigan(client):
    return client.post(
        "/patterns/new", data={"text": CARDIGAN}, headers=as_user(client),
        follow_redirects=False,
    )


def pick(client, size, pattern_id="cardigan"):
    return client.post(
        f"/p/{pattern_id}/size", data={"size": size}, headers=as_user(client),
        follow_redirects=False,
    )


def view(client, pattern_id="cardigan"):
    return client.get(f"/p/{pattern_id}", headers=as_user(client))


def advance(client, pattern_id="cardigan"):
    return client.post(
        f"/p/{pattern_id}/advance", data={"direction": "next"}, headers=as_user(client)
    )


# ------------------------------------------------------------------- parsing

def test_sizes_are_read():
    pattern = parse_yaml(CARDIGAN)
    assert pattern.sizes == ["XS/S", "M", "L"]
    assert pattern.has_sizes is True


def at(section, row: int):
    return section.walk.cursor_for_row(row)


def says(section, row: int):
    return section.instruction_for(at(section, row))


def test_shared_rows_apply_to_every_size():
    ribbing = parse_yaml(CARDIGAN).sections[0]
    for size in ("XS/S", "M", "L"):
        assert says(ribbing.for_size(size), 1).startswith("K1.")


def test_each_size_gets_its_own_row_count():
    """The whole reason rows are stored per size."""
    back = parse_yaml(CARDIGAN).sections[1]
    assert back.for_size("XS/S").last_row == 2
    assert back.for_size("M").last_row == 3
    assert back.for_size("L").last_row == 4


def test_each_size_gets_its_own_text():
    back = parse_yaml(CARDIGAN).sections[1]
    assert "85" in says(back.for_size("XS/S"), 1)
    assert "101" in says(back.for_size("L"), 1)


def test_an_unknown_size_falls_back_rather_than_crashing():
    back = parse_yaml(CARDIGAN).sections[1]
    assert back.for_size("XXXL").steps == []


def test_a_one_size_pattern_needs_no_size():
    pattern = parse_yaml(
        "id: scarf\nname: S\nsections: [{id: m, rows: ['K2. P2.']}]"
    )
    assert pattern.has_sizes is False
    assert pattern.resolve_size(None) is None
    assert says(pattern.section(0).for_size(None), 1) == "K2. P2."


# ---------------------------------------------------------------- validation

def test_rows_split_by_size_without_a_sizes_list_is_rejected():
    with pytest.raises(PatternError, match="no `sizes` list"):
        parse_yaml("id: a-b\nname: X\nsections: [{id: s, rows: {M: ['x']}}]")


def test_rows_mentioning_an_unknown_size_is_rejected():
    with pytest.raises(PatternError, match="not in `sizes`"):
        parse_yaml(
            "id: a-b\nname: X\nsizes: [M]\nsections: [{id: s, rows: {XL: ['x']}}]"
        )


def test_rows_missing_a_size_is_rejected():
    """Silently falling back would knit somebody the wrong size."""
    with pytest.raises(PatternError, match="missing size"):
        parse_yaml(
            "id: a-b\nname: X\nsizes: [M, L]\nsections: [{id: s, rows: {M: ['x']}}]"
        )


def test_duplicate_sizes_are_rejected():
    with pytest.raises(PatternError, match="duplicate"):
        parse_yaml("id: a-b\nname: X\nsizes: [M, M]\nsections: [{id: s, rows: ['x']}]")


def test_empty_sizes_list_is_rejected():
    with pytest.raises(PatternError, match="non-empty list"):
        parse_yaml("id: a-b\nname: X\nsizes: []\nsections: [{id: s, rows: ['x']}]")


def test_a_repeat_is_checked_against_the_shortest_size():
    with pytest.raises(PatternError, match="rows that exist"):
        parse_yaml(
            "id: a-b\nname: X\nsizes: [S, L]\nsections:\n"
            "  - id: s\n    rows:\n      S: ['one']\n      L: ['one', 'two', 'three']\n"
            "    repeat: {from_row: 1, to_row: 3, until: forever}\n"
        )


# ------------------------------------------------------------- stitch counts

def test_stitch_counts_are_read():
    back = parse_yaml(CARDIGAN).sections[1].for_size("M")
    assert back.stitches_for(at(back, 1)) == 93
    assert back.stitches_for(at(back, 2)) is None


def test_a_plain_string_row_still_works():
    section = parse_yaml(
        "id: a-b\nname: X\nsections: [{id: s, rows: ['K2. P2.']}]"
    ).sections[0].for_size(None)
    assert says(section, 1) == "K2. P2."
    assert section.stitches_for(at(section, 1)) is None


def test_a_row_mapping_needs_text():
    with pytest.raises(PatternError, match="non-empty `text`"):
        parse_yaml("id: a-b\nname: X\nsections: [{id: s, rows: [{stitches: 4}]}]")


def test_stitches_must_be_a_number():
    with pytest.raises(PatternError, match="whole number"):
        parse_yaml(
            "id: a-b\nname: X\nsections: [{id: s, rows: [{text: x, stitches: lots}]}]"
        )


def test_negative_stitches_are_rejected():
    with pytest.raises(PatternError, match="negative"):
        parse_yaml(
            "id: a-b\nname: X\nsections: [{id: s, rows: [{text: x, stitches: -3}]}]"
        )


def test_the_stitch_count_is_shown_as_a_check(client):
    add_cardigan(client)
    pick(client, "M")
    advance(client)
    advance(client)  # into the Back section, row 1
    body = view(client).text
    assert "You should have 93 stitches" in body


def test_one_stitch_is_not_pluralised(tmp_path):
    section = parse_yaml(
        "id: a-b\nname: X\nsections: [{id: s, rows: [{text: x, stitches: 1}]}]"
    ).sections[0].for_size(None)
    assert section.stitches_for(at(section, 1)) == 1


# -------------------------------------------------------------- picking a size

def test_a_multi_size_pattern_asks_for_a_size_first(client):
    add_cardigan(client)
    body = view(client).text
    assert "Which size are you knitting?" in body
    assert "Row 1" not in body


def test_picking_a_size_shows_the_rows(client):
    add_cardigan(client)
    assert pick(client, "M").status_code == 303
    body = view(client).text
    assert "Row 1" in body
    assert "Size M" in body


def test_the_size_is_remembered_across_devices(client):
    add_cardigan(client)
    pick(client, "L")
    assert "Size L" in view(client).text  # fresh request, new token, no cookies


def test_the_list_shows_the_size_alongside_the_row(client):
    add_cardigan(client)
    pick(client, "M")
    advance(client)
    body = client.get("/", headers=as_user(client)).text
    assert "Row 2" in body
    assert "M" in body


def test_the_size_is_per_person(client):
    add_cardigan(client)
    pick(client, "M")
    other = {auth.JWT_HEADER: client.access.token(email="two@example.com")}
    assert "Which size are you knitting?" in client.get("/p/cardigan", headers=other).text


def test_an_invalid_size_is_refused(client):
    add_cardigan(client)
    r = client.post(
        "/p/cardigan/size", data={"size": "XXXL"}, headers=as_user(client),
        follow_redirects=False,
    )
    assert r.status_code == 400


def test_changing_size_starts_the_piece_again(client):
    """Row 3 of M isn't row 3 of L, so it must not pretend otherwise."""
    add_cardigan(client)
    pick(client, "M")
    advance(client)
    advance(client)
    assert "Back" in view(client).text  # into the second section

    pick(client, "L")
    body = view(client).text
    assert "Row 1" in body
    assert "Size L" in body
    assert "Ribbing" in body  # right back to the first section, not row 3 of L


def test_changing_size_really_changes_the_rows(client):
    add_cardigan(client)
    pick(client, "M")
    advance(client)
    advance(client)
    assert "Cast on 93 sts." in view(client).text

    pick(client, "L")
    advance(client)
    advance(client)
    assert "Cast on 101 sts." in view(client).text


def test_repicking_the_same_size_keeps_your_row(client):
    add_cardigan(client)
    pick(client, "M")
    advance(client)
    pick(client, "M")
    assert "Row 2" in view(client).text


def test_the_change_size_page_marks_the_current_size(client):
    add_cardigan(client)
    pick(client, "M")
    body = client.get("/p/cardigan/size", headers=as_user(client)).text
    assert "chosen" in body
    assert "starts the piece again" in body


def test_one_size_patterns_have_no_size_page(client):
    r = client.get("/p/bernat-knit-triangle-shawl/size", headers=as_user(client))
    assert r.status_code == 404


def test_reset_keeps_the_size(client):
    add_cardigan(client)
    pick(client, "L")
    advance(client)
    client.post("/p/cardigan/reset", headers=as_user(client), follow_redirects=False)
    body = view(client).text
    assert "Size L" in body
    assert "Row 1" in body


def test_choosing_a_size_needs_an_identity(client):
    add_cardigan(client)
    assert client.post("/p/cardigan/size", data={"size": "M"}).status_code == 403
    assert client.get("/p/cardigan/size").status_code == 403
