"""Loading patterns from YAML and working out what a given row says.

Patterns are data, not code. They live in a directory on the data volume, not
in this repo and not in the image, so adding one is dropping a file in rather
than a commit and a redeploy. `examples/` in the repo holds exactly one
pattern, as a worked example of the format.

A section is a list of **steps** — see app/steps.py — because patterns are not
flat lists of rows. "Rep last 2 rows until the cuff measures 2 inches, then
continue" has no row count; only the knitter can end it. The row *number* is
counted as you go, so it stays honest however long a repeat runs.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .steps import Cursor, RepeatBlock, Row, Step, Walk

#: The pattern spec this decoder reads. Documented in docs/PATTERN-SPEC.md.
#: Bump it whenever the format changes in a way an older decoder would read
#: wrongly, and record the change in that file.
SPEC_VERSION = 1

#: Oldest spec still readable. Raise this only when dropping support, which
#: means every pattern file at that version needs converting first.
OLDEST_READABLE_SPEC = 1

#: Files written before versioning existed are version 1 by definition.
ASSUMED_SPEC = 1

#: Shipped in the image purely so a fresh install isn't empty.
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def pattern_dir() -> Path:
    """Where the real patterns live. Read at call time so tests can move it."""
    return Path(os.environ.get("ROWKEEPER_PATTERN_DIR", "/data/patterns"))


#: Key used for rows that are the same whatever size you're knitting.
ANY_SIZE = None


class SizedSection:
    """A section resolved for one size: an ordered list of steps.

    A step is a single row or a repeat block. Position is a `Cursor`, not an
    index, because a repeat block has no length until the knitter says so.
    """

    def __init__(self, id: str, name: str, steps: list[Step], finish: str | None) -> None:
        self.id = id
        self.name = name
        self.steps = steps
        self.finish = finish
        self.walk = Walk(steps)

    def row_at(self, cursor: Cursor) -> Row | None:
        return self.walk.row_at(cursor)

    def instruction_for(self, cursor: Cursor) -> str | None:
        row = self.walk.row_at(cursor)
        return row.text if row else None

    def stitches_for(self, cursor: Cursor) -> int | None:
        row = self.walk.row_at(cursor)
        return row.stitches if row else None

    def repeat_at(self, cursor: Cursor) -> RepeatBlock | None:
        return self.walk.repeat_at(cursor)

    def outline(self) -> list:
        """The section written out in full, for reading."""
        return self.walk.outline()

    def next_step_after(self, cursor: Cursor) -> Row | None:
        """The first row of whatever follows this step. Shown when confirming
        that an open-ended repeat is finished, so the knitter can check it is
        really the next thing they expect to work."""
        moved = self.walk.next(cursor, leave_repeat=True)
        return self.walk.row_at(moved)

    @property
    def is_endless(self) -> bool:
        return any(isinstance(step, RepeatBlock) for step in self.steps)

    @property
    def last_row(self) -> int | None:
        """Row count, or None when a repeat block makes it unknowable."""
        return None if self.is_endless else len(self.steps)


@dataclass(frozen=True)
class Section:
    id: str
    name: str
    #: Keyed by size name, or ANY_SIZE when every size knits the same steps.
    steps_by_size: dict[str | None, list[Step]]
    finish: str | None

    def for_size(self, size: str | None) -> SizedSection:
        steps = self.steps_by_size.get(size)
        if steps is None:
            steps = self.steps_by_size.get(ANY_SIZE, [])
        return SizedSection(self.id, self.name, steps, self.finish)


@dataclass(frozen=True)
class Pattern:
    id: str
    name: str
    designer: str | None
    source: str | None
    skill_level: str | None
    measurements: str | None
    gauge: str | None
    materials: list[str]
    notes: list[str]
    sections: list[Section]
    #: Empty for a one-size pattern. Otherwise the knitter picks one.
    sizes: list[str]
    #: Abbreviations this pattern uses, mapped to what they mean. Written by
    #: the conversion skill; empty for a file that predates it, which renders
    #: exactly as it always has.
    glossary: dict[str, str] = field(default_factory=dict)
    #: Pattern spec this file was written for. See docs/PATTERN-SPEC.md.
    spec: int = SPEC_VERSION

    @property
    def has_many_sections(self) -> bool:
        return len(self.sections) > 1

    @property
    def has_sizes(self) -> bool:
        return bool(self.sizes)

    def section(self, index: int) -> Section:
        return self.sections[index]

    def resolve_size(self, size: str | None) -> str | None:
        """The size to knit: the chosen one if it's still valid, else none."""
        if not self.sizes:
            return None
        return size if size in self.sizes else None


class PatternError(ValueError):
    """The YAML isn't a usable pattern. The message is shown to the user."""


#: Patterns are short text files. Anything bigger is a mistake or an attack.
MAX_PATTERN_BYTES = 256 * 1024

_SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,78}[a-z0-9]$")


def spec_version(data: dict) -> int:
    """The spec a pattern is written for, or an apology if we can't read it.

    Checked before anything else: a file from a different spec may *look*
    valid field by field and still mean something different, so there is no
    point validating the rest of it.
    """
    raw = data.get("spec", ASSUMED_SPEC)
    if isinstance(raw, bool) or not isinstance(raw, int):
        try:
            raw = int(str(raw).strip())
        except (TypeError, ValueError):
            raise PatternError(
                f"`spec` must be a whole number, e.g. `spec: {SPEC_VERSION}`. "
                f"Got {data.get('spec')!r}."
            ) from None

    if raw > SPEC_VERSION:
        raise PatternError(
            f"Sorry — this pattern is written for pattern spec v{raw}, and this "
            f"copy of Rowkeeper only reads up to v{SPEC_VERSION}. Update "
            "Rowkeeper, or save the pattern for the older spec."
        )
    if raw < OLDEST_READABLE_SPEC:
        raise PatternError(
            f"Sorry — this pattern is written for pattern spec v{raw}, which "
            f"this copy of Rowkeeper no longer reads. It needs converting to "
            f"v{SPEC_VERSION}. See docs/PATTERN-SPEC.md for what changed."
        )
    return raw


def validate(data: object) -> None:
    """Check a parsed pattern well enough to give a useful error message."""
    if not isinstance(data, dict):
        raise PatternError("The file must be a YAML mapping, starting with `id:`.")

    spec_version(data)

    missing = [field for field in ("id", "name", "sections") if not data.get(field)]
    if missing:
        raise PatternError(f"Missing required field(s): {', '.join(missing)}.")

    pattern_id = str(data["id"])
    if not _SAFE_ID.match(pattern_id):
        raise PatternError(
            "`id` must be lowercase letters, numbers and hyphens, e.g. "
            "`bernat-knit-triangle-shawl`. It becomes the filename."
        )

    sizes = _validated_sizes(data.get("sizes"))
    _validated_glossary(data.get("glossary"))

    sections = data["sections"]
    if not isinstance(sections, list) or not sections:
        raise PatternError("`sections` must be a non-empty list.")

    for index, section in enumerate(sections, start=1):
        where = f"Section {index}"
        if not isinstance(section, dict):
            raise PatternError(f"{where} must be a mapping with an `id` and `rows`.")
        if not section.get("id"):
            raise PatternError(f"{where} is missing `id`.")

        steps_by_size = _validated_rows(section.get("rows"), sizes, where)

        repeat = section.get("repeat")
        if repeat is None:
            continue
        _validate_legacy_repeat(repeat, steps_by_size, where)


def _validate_legacy_repeat(
    repeat: object, steps_by_size: dict[str | None, list[Step]], where: str
) -> None:
    """The original section-level `repeat: {from_row, to_row, until}`.

    Still supported, and now equivalent to a repeat block wrapping those rows.
    """
    if not isinstance(repeat, dict):
        raise PatternError(f"{where}: `repeat` must be a mapping.")
    for field in ("from_row", "to_row", "until"):
        if not repeat.get(field):
            raise PatternError(f"{where}: `repeat` is missing `{field}`.")
    try:
        start, end = int(repeat["from_row"]), int(repeat["to_row"])
    except (TypeError, ValueError):
        raise PatternError(f"{where}: `from_row` and `to_row` must be numbers.") from None

    for steps in steps_by_size.values():
        if any(isinstance(step, RepeatBlock) for step in steps):
            raise PatternError(
                f"{where}: use either a section-level `repeat`, or `repeat:` blocks "
                "inside `rows` — not both."
            )
        if not 1 <= start <= end <= len(steps):
            raise PatternError(
                f"{where}: `repeat` must point at rows that exist — "
                f"from_row {start} to to_row {end}, but there are {len(steps)} rows."
            )


def _apply_legacy_repeat(steps: list[Step], repeat: dict) -> list[Step]:
    """Fold a section-level repeat into a repeat block over the same rows.

    The first pass through those rows *is* the first repetition, so this is
    exactly what the old form meant — except rows after `to_row` are now
    reachable once the knitter says the repeat is done.
    """
    start, end = int(repeat["from_row"]), int(repeat["to_row"])
    block = RepeatBlock(rows=list(steps[start - 1 : end]), until=str(repeat["until"]))
    return [*steps[: start - 1], block, *steps[end:]]


def _validated_sizes(raw: object) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not raw:
        raise PatternError("`sizes` must be a non-empty list, or left out entirely.")
    sizes = [str(s) for s in raw]
    if len(set(sizes)) != len(sizes):
        raise PatternError("`sizes` has a duplicate in it.")
    return sizes


def _validated_glossary(raw: object) -> dict[str, str]:
    """`glossary` maps an abbreviation to what it means, or is left out.

    Absent is the normal case for anything written before the conversion skill
    existed, so it is not an error — it just means no term is tappable.
    """
    if raw is None:
        return {}
    if not isinstance(raw, dict) or not raw:
        raise PatternError(
            "`glossary` must be a mapping of abbreviation to meaning, e.g. "
            "`K2tog: Knit two stitches together as one.` — or left out entirely."
        )

    out: dict[str, str] = {}
    for key, definition in raw.items():
        term = str(key).strip()
        if not term:
            raise PatternError("`glossary` has an entry with no abbreviation.")
        if not isinstance(definition, str) or not definition.strip():
            raise PatternError(
                f"`glossary` entry `{term}` needs a meaning written out. An "
                "abbreviation with no explanation helps nobody."
            )
        if term.lower() in {seen.lower() for seen in out}:
            raise PatternError(
                f"`glossary` defines `{term}` twice, give or take capitals."
            )
        out[term] = definition.strip()
    return out


def _validated_row(raw: object, where: str) -> Row:
    """A row is a string, or a mapping with `text` and an optional `stitches`."""
    if isinstance(raw, str):
        return Row(text=raw)
    if not isinstance(raw, dict):
        raise PatternError(
            f"{where}: each row must be a line of text, or a mapping with `text`."
        )
    if "repeat" in raw:
        raise PatternError(f"{where}: a repeat block can't contain another repeat.")
    text = raw.get("text")
    if not isinstance(text, str) or not text.strip():
        raise PatternError(f"{where}: a row mapping needs a non-empty `text`.")

    stitches = raw.get("stitches")
    if stitches is None:
        return Row(text=text)
    try:
        count = int(stitches)
    except (TypeError, ValueError):
        raise PatternError(f"{where}: `stitches` must be a whole number.") from None
    if count < 0:
        raise PatternError(f"{where}: `stitches` can't be negative.")
    return Row(text=text, stitches=count)


def _validated_step(raw: object, where: str) -> Step:
    """A step is a row, or a `repeat:` block of rows worked until something."""
    if isinstance(raw, dict) and "repeat" in raw:
        block = raw["repeat"]
        if not isinstance(block, dict):
            raise PatternError(f"{where}: `repeat` must be a mapping with `until` and `rows`.")
        until = block.get("until")
        if not isinstance(until, str) or not until.strip():
            raise PatternError(
                f"{where}: `repeat` needs an `until` saying when to stop, "
                'e.g. until: \'the cuff measures 2" [5 cm]\'.'
            )
        rows = block.get("rows")
        if not isinstance(rows, list) or not rows:
            raise PatternError(f"{where}: `repeat` needs a non-empty `rows` list.")
        return RepeatBlock(
            rows=[_validated_row(r, f"{where} repeat row {i}") for i, r in enumerate(rows, 1)],
            until=until,
        )
    return _validated_row(raw, where)


def _validated_rows(
    raw: object, sizes: list[str], where: str
) -> dict[str | None, list[Step]]:
    """`rows` is one list shared by every size, or a mapping of size to list."""
    if isinstance(raw, list) and raw:
        return {ANY_SIZE: [_validated_step(r, f"{where} row {i}") for i, r in enumerate(raw, 1)]}

    if isinstance(raw, dict) and raw:
        if not sizes:
            raise PatternError(
                f"{where}: `rows` is split by size, but the pattern has no `sizes` list."
            )
        unknown = [key for key in raw if str(key) not in sizes]
        if unknown:
            raise PatternError(
                f"{where}: `rows` mentions size(s) not in `sizes`: {', '.join(map(str, unknown))}."
            )
        absent = [size for size in sizes if size not in {str(k) for k in raw}]
        if absent:
            raise PatternError(
                f"{where}: `rows` is missing size(s): {', '.join(absent)}. "
                "Every size needs its own rows once they differ."
            )
        out: dict[str | None, list[Row]] = {}
        for size in sizes:
            rows = raw[size] if size in raw else raw[next(k for k in raw if str(k) == size)]
            if not isinstance(rows, list) or not rows:
                raise PatternError(f"{where}: size {size} needs a non-empty `rows` list.")
            out[size] = [
                _validated_step(r, f"{where} ({size}) row {i}") for i, r in enumerate(rows, 1)
            ]
        return out

    raise PatternError(
        f"{where} needs a non-empty `rows` list, or a `rows` mapping of size to list."
    )


def parse_yaml(text: str) -> Pattern:
    """Turn submitted YAML into a Pattern, or raise PatternError."""
    if len(text.encode("utf-8")) > MAX_PATTERN_BYTES:
        raise PatternError("That file is too big to be a knitting pattern.")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PatternError(f"That isn't valid YAML. {exc}") from exc
    validate(data)
    return _parse(data)


def _parse(data: dict) -> Pattern:
    if not isinstance(data, dict):
        raise PatternError("The file must be a YAML mapping, starting with `id:`.")
    spec = spec_version(data)  # refuse a file from another spec before reading it
    sizes = _validated_sizes(data.get("sizes"))
    sections = []
    for index, raw in enumerate(data.get("sections", []), start=1):
        steps_by_size = _validated_rows(raw.get("rows"), sizes, f"Section {index}")
        if raw.get("repeat"):
            steps_by_size = {
                size: _apply_legacy_repeat(steps, raw["repeat"])
                for size, steps in steps_by_size.items()
            }
        sections.append(
            Section(
                id=raw["id"],
                name=raw.get("name", raw["id"]),
                steps_by_size=steps_by_size,
                finish=raw.get("finish"),
            )
        )
    return Pattern(
        spec=spec,
        sizes=sizes,
        id=data["id"],
        name=data["name"],
        designer=data.get("designer"),
        source=data.get("source"),
        skill_level=data.get("skill_level"),
        measurements=data.get("measurements"),
        gauge=data.get("gauge"),
        materials=[str(m) for m in data.get("materials", [])],
        notes=[str(n) for n in data.get("notes", [])],
        glossary=_validated_glossary(data.get("glossary")),
        sections=sections,
    )


def load_all(directory: Path) -> dict[str, Pattern]:
    """Read every pattern YAML in a directory.

    A single unreadable file is skipped rather than taking the app down with
    it — one bad edit shouldn't stop you tracking the other patterns.
    """
    patterns: dict[str, Pattern] = {}
    for path in sorted(directory.glob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            pattern = _parse(data)
        except Exception as exc:
            # Say *why*, so a spec mismatch reads as "needs converting"
            # rather than looking like the file vanished.
            print(f"rowkeeper: skipped {path.name}: {exc}")
            continue
        patterns[pattern.id] = pattern
    return patterns


class Library:
    """The patterns on disk, re-read when the directory changes.

    Patterns live on a volume rather than in the image, so "edit a file, see
    it on your phone" should not require a restart. Each lookup stats the
    directory, which is cheap for a handful of small files.
    """

    def __init__(self, directory: Path | None = None) -> None:
        self._directory = directory
        self._patterns: dict[str, Pattern] = {}
        self._signature: tuple | None = None

    @property
    def directory(self) -> Path:
        return self._directory or pattern_dir()

    def seed_if_empty(self) -> None:
        """Copy the bundled example in on a fresh install, once.

        Only when the directory has no patterns at all. Deleting the example is
        meant to stick, so an empty-but-existing directory stays empty.
        """
        directory = self.directory
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.glob("*.yaml")) or (directory / ".seeded").exists():
            return
        for example in sorted(EXAMPLES_DIR.glob("*.yaml")):
            shutil.copy2(example, directory / example.name)
        (directory / ".seeded").touch()

    def _current_signature(self) -> tuple:
        try:
            files = sorted(self.directory.glob("*.yaml"))
        except OSError:
            return ()
        out = []
        for path in files:
            try:
                stat = path.stat()
            except OSError:
                continue
            out.append((path.name, stat.st_mtime_ns, stat.st_size))
        return tuple(out)

    def all(self) -> dict[str, Pattern]:
        signature = self._current_signature()
        if signature != self._signature:
            self._patterns = load_all(self.directory)
            self._signature = signature
        return self._patterns

    def get(self, pattern_id: str) -> Pattern | None:
        return self.all().get(pattern_id)

    def save(self, text: str, *, replace: bool = False) -> Pattern:
        """Validate submitted YAML and write it into the pattern directory.

        The filename comes from the validated `id`, which is restricted to
        lowercase letters, numbers and hyphens — so it cannot escape the
        directory however the submission is crafted.
        """
        pattern = parse_yaml(text)

        directory = self.directory
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / f"{pattern.id}.yaml"

        if destination.exists() and not replace:
            raise PatternError(
                f"A pattern with the id `{pattern.id}` is already here. "
                "Tick replace if you meant to overwrite it."
            )

        # Write beside the target and move into place, so a failure part-way
        # through can't leave a half-written pattern being served.
        temporary = destination.with_suffix(".yaml.tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(destination)

        self._signature = None  # force a re-read on the next lookup
        return pattern
