"""Tests for row resolution — the one piece of real logic in the app."""

from app.glossary import segments
from app.patterns import EXAMPLES_DIR, load_all
from app.steps import RepeatBlock

SHAWL = "bernat-knit-triangle-shawl"


def shawl_section():
    """The one-size example, resolved — one size means no size."""
    return load_all(EXAMPLES_DIR)[SHAWL].sections[0].for_size(None)


def at(section, row: int):
    """The cursor for an absolute row number."""
    return section.walk.cursor_for_row(row)


def says(section, row: int):
    return section.instruction_for(at(section, row))


def test_example_pattern_loads():
    patterns = load_all(EXAMPLES_DIR)
    assert SHAWL in patterns
    assert patterns[SHAWL].name == "Knit Triangle Shawl"
    assert patterns[SHAWL].has_sizes is False


def test_written_rows_come_back_verbatim():
    s = shawl_section()
    assert says(s, 1) == "Kfb. K1."
    assert says(s, 3) == "Kfb. K2tog. K1."
    assert says(s, 11) == "Kfb. Knit to last 6 sts. Place marker. K2tog. K4."
    assert says(s, 13) == "Kfb. Knit to last 6 sts. Slip marker. K2tog. K4."


def test_alt_rows_were_expanded():
    s = shawl_section()
    for even in (4, 6, 8, 10, 12):
        assert says(s, even) == "Knit to last st. Kfb."


def test_repeat_continues_past_the_written_rows():
    s = shawl_section()
    # Rows 14/15 are another pass through rows 12/13, and so on forever.
    assert says(s, 14) == says(s, 12)
    assert says(s, 15) == says(s, 13)
    assert says(s, 16) == says(s, 12)
    assert says(s, 201) == says(s, 13)
    assert says(s, 10_000) is not None


def test_the_trailing_repeat_became_a_repeat_block():
    """The old section-level `repeat` is now a block over the same rows."""
    s = shawl_section()
    assert isinstance(s.steps[-1], RepeatBlock)
    assert s.steps[-1].length == 2
    assert s.is_endless is True
    assert s.last_row is None
    assert '70"' in s.steps[-1].until


def test_the_repeat_is_reported_once_you_are_in_it():
    s = shawl_section()
    assert s.repeat_at(at(s, 11)) is None
    assert s.repeat_at(at(s, 12)) is not None
    assert s.repeat_at(at(s, 99)) is not None


def test_repetition_counts_up():
    s = shawl_section()
    assert at(s, 12).repetition == 0  # first time through
    assert at(s, 14).repetition == 1
    assert at(s, 16).repetition == 2


def test_row_zero_and_below_are_nothing():
    s = shawl_section()
    assert says(s, 0) == "Kfb. K1."  # clamped to the first row
    assert at(s, 0) == at(s, 1)


def test_upcoming_shows_the_next_two_rows():
    s = shawl_section()
    assert s.walk.upcoming(at(s, 1), 1) == [
        (2, "K2. Kfb."),
        (3, "Kfb. K2tog. K1."),
    ]
    assert [n for n, _ in s.walk.upcoming(at(s, 99), 99)] == [100, 101]


def all_rows(pattern):
    """Every row of every section, repeat blocks included."""
    for section in pattern.sections:
        for steps in section.steps_by_size.values():
            for step in steps:
                yield from (step.rows if isinstance(step, RepeatBlock) else [step])


def test_the_example_carries_a_glossary():
    pattern = load_all(EXAMPLES_DIR)[SHAWL]
    assert pattern.glossary["K2tog"]
    assert pattern.glossary["Kfb"]


def test_the_example_explains_every_row_it_has():
    """The conversion skill's contract: no row leaves a knitter with nothing
    to tap. Every row of the shawl works a named stitch."""
    pattern = load_all(EXAMPLES_DIR)[SHAWL]
    for row in all_rows(pattern):
        found = [key for _, key in segments(row.text, pattern.glossary) if key]
        assert found, f"no glossary term found in {row.text!r}"


def test_the_example_has_no_glossary_entries_it_never_uses():
    """A glossary is for the terms this pattern uses, not a dictionary."""
    pattern = load_all(EXAMPLES_DIR)[SHAWL]
    used = {
        key
        for row in all_rows(pattern)
        for _, key in segments(row.text, pattern.glossary)
        if key
    }
    assert set(pattern.glossary) - used == set()
