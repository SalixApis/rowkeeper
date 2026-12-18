"""Finding abbreviations in a row, so a knitter can tap one and be told.

The knitting knowledge is deliberately *not* here. What `K2tog` means is the
conversion skill's business — it already has to read a published pattern and
work out what each row does, and knowing that `kf&b` and `K1f&b` are the same
stitch is the same judgment. The skill writes the definitions into the pattern
file as `glossary:`, and this module only finds terms a pattern has already
declared. That keeps the row counter a row counter, and means a translated or
re-themed vocabulary is a change to the data, not to the app.

Matching rules, in the order they matter:

- **Longest key first.** A pattern that defines both `K2` and `K2tog` must read
  `K2tog` as one term, not as `K2` followed by stray letters.
- **Not inside a longer word.** `st` must not light up inside `sts`.
- **Case-insensitively**, resolving back to the glossary's spelling. The skill
  normalizes, but a file dropped onto the volume by hand may not have been, and
  being forgiving here costs nothing.
"""

from __future__ import annotations

import re
from functools import lru_cache

#: A run of the row's text, and the glossary key it is a term for — or None
#: when it is just prose. Concatenating the text of every segment of a row
#: gives the row back unchanged, which is what keeps rendering honest.
Segment = tuple[str, str | None]


@lru_cache(maxsize=32)
def _matcher(keys: tuple[str, ...]) -> re.Pattern[str]:
    """One alternation of every term, longest first so it wins the position.

    The bounds are `(?<!\\w)`/`(?!\\w)` rather than `\\b`, because a key may
    begin or end with a non-word character — `kf&b`, `yo*` — and there `\\b`
    asserts the opposite of what is wanted.
    """
    longest_first = sorted(keys, key=len, reverse=True)
    alternation = "|".join(re.escape(key) for key in longest_first)
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE)


def segments(text: str, glossary: dict[str, str]) -> list[Segment]:
    """Split a row into plain runs and term hits, in order."""
    if not text:
        return []
    if not glossary:
        return [(text, None)]

    canonical = {key.lower(): key for key in glossary}
    out: list[Segment] = []
    position = 0

    for hit in _matcher(tuple(glossary)).finditer(text):
        if hit.start() > position:
            out.append((text[position : hit.start()], None))
        found = hit.group(0)
        out.append((found, canonical[found.lower()]))
        position = hit.end()

    if position < len(text):
        out.append((text[position:], None))
    return out


def define(glossary: dict[str, str], term: str) -> tuple[str, str] | None:
    """The canonical spelling and definition of a term, or None if absent."""
    for key, definition in glossary.items():
        if key.lower() == term.lower():
            return key, definition
    return None
