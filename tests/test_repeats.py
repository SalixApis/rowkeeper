"""Tests for repeat blocks in the middle of a section.

The cuff case: "Rep last 2 rows until work measures 2 inches. Next row: ..."
Nothing can know how many rows that takes, so leaving the repeat is always the
knitter's decision — and it asks first.
"""

from __future__ import annotations

from app import auth
from app.patterns import parse_yaml
from app.steps import Cursor

MITTEN = """
id: mitten
name: Mitten
sections:
  - id: cuff
    name: Cuff
    rows:
      - text: "Cast on 56 sts."
        stitches: 56
      - repeat:
          until: 'the cuff measures 2.5 inches'
          rows:
            - "*With MC, K2. With A, K2. Rep from * around."
            - "*With MC, K2. With A, P2. Rep from * around."
      - text: "With MC, *K7. M1. Rep from * around."
        stitches: 64
      - "Work first 2 rnds of Chart I."
  - id: thumb
    name: Thumb
    rows:
      - "Join MC to base of thumb."
"""


def as_user(client, email="knitter@example.com"):
    return {auth.JWT_HEADER: client.access.token(email=email)}


def add(client, text=MITTEN):
    return client.post(
        "/patterns/new", data={"text": text}, headers=as_user(client),
        follow_redirects=False,
    )


def view(client, pattern_id="mitten"):
    return client.get(f"/p/{pattern_id}", headers=as_user(client))


def advance(client, direction="next", pattern_id="mitten"):
    return client.post(
        f"/p/{pattern_id}/advance", data={"direction": direction},
        headers=as_user(client),
    )


def finish_repeat(client, pattern_id="mitten"):
    return client.post(
        f"/p/{pattern_id}/finish-repeat", headers={**as_user(client), "HX-Request": "true"}
    )


# ------------------------------------------------------------------- parsing

def section(text=MITTEN, index=0):
    return parse_yaml(text).sections[index].for_size(None)


def test_a_repeat_block_is_one_step():
    cuff = section()
    assert len(cuff.steps) == 4  # cast on, the block, the increase rnd, chart
    assert cuff.is_endless is True
    assert cuff.last_row is None


def test_rows_before_during_and_after_the_repeat():
    cuff = section()
    walk = cuff.walk
    assert cuff.instruction_for(walk.cursor_for_row(1)) == "Cast on 56 sts."
    assert "K2. With A, K2" in cuff.instruction_for(walk.cursor_for_row(2))
    assert "K2. With A, P2" in cuff.instruction_for(walk.cursor_for_row(3))
    # Without being told to stop, it keeps cycling those two rows.
    assert "K2. With A, K2" in cuff.instruction_for(walk.cursor_for_row(4))
    assert "K2. With A, P2" in cuff.instruction_for(walk.cursor_for_row(101))


def test_the_rows_after_a_repeat_are_reachable_only_by_leaving():
    cuff = section()
    walk = cuff.walk
    inside = walk.cursor_for_row(9)
    assert cuff.repeat_at(inside) is not None

    after = walk.next(inside, leave_repeat=True)
    assert cuff.instruction_for(after).startswith("With MC, *K7")
    assert cuff.stitches_for(after) == 64


def test_leaving_the_last_step_finishes_the_section():
    cuff = section()
    walk = cuff.walk
    assert walk.next(Cursor(step=3)).is_finished


def test_repetition_counts_from_one():
    cuff = section()
    walk = cuff.walk
    assert walk.cursor_for_row(2).repetition == 0
    assert walk.cursor_for_row(4).repetition == 1
    assert walk.cursor_for_row(6).repetition == 2


def test_going_back_inside_a_repeat():
    cuff = section()
    walk = cuff.walk
    here = walk.cursor_for_row(6)
    assert walk.previous(here) == walk.cursor_for_row(5)
    assert walk.previous(walk.previous(here)) == walk.cursor_for_row(4)


def test_a_nested_repeat_is_rejected():
    import pytest

    from app.patterns import PatternError

    with pytest.raises(PatternError, match="another repeat"):
        parse_yaml(
            "id: a-b\nname: X\nsections:\n  - id: s\n    rows:\n"
            "      - repeat:\n          until: forever\n          rows:\n"
            "            - repeat: {until: x, rows: ['y']}\n"
        )


def test_a_repeat_without_until_is_rejected():
    import pytest

    from app.patterns import PatternError

    with pytest.raises(PatternError, match="when to stop"):
        parse_yaml(
            "id: a-b\nname: X\nsections: [{id: s, rows: [{repeat: {rows: ['x']}}]}]"
        )


def test_mixing_both_repeat_forms_is_rejected():
    import pytest

    from app.patterns import PatternError

    with pytest.raises(PatternError, match="not both"):
        parse_yaml(
            "id: a-b\nname: X\nsections:\n  - id: s\n    rows:\n"
            "      - repeat: {until: x, rows: ['y']}\n"
            "    repeat: {from_row: 1, to_row: 1, until: z}\n"
        )


# ---------------------------------------------------------------- in the app

def test_the_repeat_shows_its_condition_and_repetition(client):
    add(client)
    advance(client)  # into the block
    body = view(client).text
    assert "Repeating until the cuff measures 2.5 inches" in body
    assert "Repetition 1" in body


def test_row_complete_keeps_cycling(client):
    add(client)
    for _ in range(5):
        advance(client)
    body = view(client).text
    assert "Row 6" in body
    assert "Repetition 3" in body
    assert "K2. With A, K2" in body


def test_the_finish_button_only_shows_inside_a_repeat(client):
    add(client)
    assert "That&#39;s long enough" not in view(client).text  # row 1, cast on
    advance(client)
    assert "long enough" in view(client).text


def test_finishing_asks_before_it_acts(client):
    """A mistap costs one tap, not a ripped-out cuff."""
    add(client)
    advance(client)
    advance(client)
    body = finish_repeat(client).text
    assert "Finished repeating?" in body
    assert "the cuff measures 2.5 inches" in body
    assert "With MC, *K7" in body          # what comes next, to check against
    assert "You should have 64 stitches" in body

    # Nothing moved yet.
    assert "Repeating until" in view(client).text


def test_backing_out_of_the_confirm_leaves_you_where_you_were(client):
    add(client)
    advance(client)
    advance(client)
    finish_repeat(client)
    body = client.get(
        "/p/mitten/tracker", headers={**as_user(client), "HX-Request": "true"}
    ).text
    assert "Repeating until" in body
    assert "Row 3" in body


def test_confirming_moves_past_the_repeat(client):
    add(client)
    advance(client)
    advance(client)
    finish_repeat(client)
    advance(client, direction="leave")

    body = view(client).text
    assert "With MC, *K7" in body
    assert "You should have 64 stitches" in body
    assert "Repeating until" not in body
    assert "Row 4" in body  # the row number kept counting through the repeat


def test_the_row_number_keeps_counting_through_a_long_repeat(client):
    add(client)
    for _ in range(20):
        advance(client)
    advance(client, direction="leave")
    body = view(client).text
    assert "Row 22" in body
    assert "With MC, *K7" in body


def test_finishing_the_last_step_moves_to_the_next_section(client):
    add(client)
    advance(client)                      # into the repeat
    advance(client, direction="leave")   # out of it
    advance(client)                      # chart row
    advance(client)                      # end of cuff -> thumb
    body = view(client).text
    assert "Thumb" in body
    assert "Join MC to base of thumb." in body
    assert "Row 1" in body               # a new piece starts at row 1


def test_finish_repeat_outside_a_repeat_just_shows_the_tracker(client):
    add(client)
    body = finish_repeat(client).text
    assert "Finished repeating?" not in body
    assert "Cast on 56 sts." in body


def test_the_confirm_screen_works_without_htmx(client):
    add(client)
    advance(client)
    r = client.post("/p/mitten/finish-repeat", headers=as_user(client))
    assert r.status_code == 200
    assert "<html" in r.text  # a whole page, not a bare fragment
    assert "Finished repeating?" in r.text


def test_finishing_needs_an_identity(client):
    add(client)
    assert client.post("/p/mitten/finish-repeat").status_code == 403
    assert client.get("/p/mitten/tracker").status_code == 403


# ------------------------------------------------------- the old example still

def test_the_shawl_can_now_be_cast_off(client):
    """The old section-level repeat ran forever with no way to end it."""
    shawl = "bernat-knit-triangle-shawl"
    for _ in range(13):
        advance(client, pattern_id=shawl)
    assert "Repeating until" in view(client, shawl).text

    advance(client, direction="leave", pattern_id=shawl)
    assert "Finished" in view(client, shawl).text
