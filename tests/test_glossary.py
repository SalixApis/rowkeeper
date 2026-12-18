"""Tests for finding abbreviations in a row, and for carrying their meanings.

The matching rules are the whole risk here: `K2tog` must beat `K2`, and `st`
must not light up inside `sts`. Everything else is plumbing.
"""

import pytest

from app.glossary import define, segments
from app.patterns import PatternError, parse_yaml

SHAWL_TERMS = {
    "K1": "Knit one stitch.",
    "K2tog": "Knit two together.",
    "Kfb": "Knit front and back.",
}

MINIMAL_YAML = """
spec: 1
id: minimal
name: Minimal
sections:
  - id: only
    rows:
      - "K1."
"""


def test_a_row_with_no_terms_is_one_plain_segment():
    assert segments("Cast off.", SHAWL_TERMS) == [("Cast off.", None)]


def test_an_empty_glossary_leaves_the_row_alone():
    assert segments("Kfb. K1.", {}) == [("Kfb. K1.", None)]


def test_an_empty_row_has_no_segments():
    assert segments("", SHAWL_TERMS) == []


def test_terms_are_picked_out_with_the_prose_between_them():
    assert segments("Kfb. K2tog. K1.", SHAWL_TERMS) == [
        ("Kfb", "Kfb"),
        (". ", None),
        ("K2tog", "K2tog"),
        (". ", None),
        ("K1", "K1"),
        (".", None),
    ]


def test_the_longest_term_wins():
    """K2tog must not be read as K2 followed by 'tog'."""
    assert segments("K2tog.", {"K2": "...", "K2tog": "..."}) == [
        ("K2tog", "K2tog"),
        (".", None),
    ]


def test_a_term_does_not_match_inside_a_longer_word():
    assert segments("Knit to last 6 sts.", {"st": "A stitch."}) == [
        ("Knit to last 6 sts.", None)
    ]


def test_a_standalone_term_next_to_punctuation_matches():
    assert segments("Knit to last st.", {"st": "A stitch."}) == [
        ("Knit to last ", None),
        ("st", "st"),
        (".", None),
    ]


def test_a_term_at_the_very_start_and_end_matches():
    assert segments("K1", SHAWL_TERMS) == [("K1", "K1")]


def test_the_same_term_twice_is_two_hits():
    assert [key for _, key in segments("K1. K1.", SHAWL_TERMS)].count("K1") == 2


def test_the_text_survives_the_split():
    text = "Kfb. Knit to last 6 sts. Slip marker. K2tog. K4."
    assert "".join(part for part, _ in segments(text, SHAWL_TERMS)) == text


def test_a_term_is_matched_whatever_case_the_row_uses():
    """The skill normalizes, but a hand-dropped file may not have been."""
    assert segments("k2tog.", SHAWL_TERMS) == [("k2tog", "K2tog"), (".", None)]


def test_keys_with_regex_characters_are_matched_literally():
    """An alias like kf&b must not be read as a regular expression."""
    assert segments("kf&b. K1.", {"kf&b": "..."})[0] == ("kf&b", "kf&b")
    assert segments("yo.", {"yo*": "..."}) == [("yo.", None)]


def test_define_is_case_insensitive_and_returns_the_canonical_key():
    assert define(SHAWL_TERMS, "k2tog") == ("K2tog", "Knit two together.")
    assert define(SHAWL_TERMS, "ssk") is None


def test_a_pattern_without_a_glossary_still_loads():
    """Every pattern already on the volume has no glossary."""
    assert parse_yaml(MINIMAL_YAML).glossary == {}


@pytest.mark.parametrize(
    "bad",
    [
        "glossary: [K1, K2]",
        "glossary: not a mapping",
        "glossary:\n  K1:",
        "glossary:\n  K1: ''",
        "glossary:\n  '': a stitch",
    ],
)
def test_a_malformed_glossary_is_refused_with_a_reason(bad):
    """A bad paste must explain itself rather than 500 on load."""
    with pytest.raises(PatternError, match="glossary"):
        parse_yaml(MINIMAL_YAML + bad + "\n")
