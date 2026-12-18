"""Walking through a section's steps.

A section is a list of **steps**, and a step is either a single row or a
**repeat block** — rows cycled until something is true in the real world:

    Rep last 2 rows of (K1. P1) ribbing until work measures 2" [5 cm].
    Next row: ...

Nothing can know how many rows that takes; it depends on the knitter's tension
and how long they want the cuff. So position in a section is a cursor through
the steps, not an index into a flat list of rows. The row *number* is counted
alongside it, because that is what a knitter wants to see.

Leaving a repeat block is always the knitter's decision, never a row count.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Row:
    """One row. `stitches` is the designer's checkpoint, not an instruction."""

    text: str
    stitches: int | None = None


@dataclass(frozen=True)
class RepeatBlock:
    """Rows cycled until `until` is true. Has no row count, by nature."""

    rows: list[Row]
    until: str

    @property
    def length(self) -> int:
        return len(self.rows)


#: A step is one row, or a block of rows repeated until something is true.
Step = Row | RepeatBlock


@dataclass(frozen=True)
class OutlineRow:
    """One row in the written-out pattern.

    `number` is the absolute row number, or None once a repeat block earlier in
    the section has made absolute numbering unknowable — there is no honest
    number for "the row after you stop repeating", because nobody knows how
    many times that will be.
    """

    row: Row
    number: int | None
    step: int
    row_in_step: int


@dataclass(frozen=True)
class OutlineRepeat:
    """A repeat block in the written-out pattern, with its rows in order."""

    until: str
    rows: list[OutlineRow]
    step: int


#: One entry of a written-out section.
OutlineEntry = OutlineRow | OutlineRepeat


@dataclass(frozen=True)
class Cursor:
    """Where someone is: which step, how far into it, and which time around."""

    step: int = 0
    row_in_step: int = 0
    #: 0-based. Only meaningful inside a repeat block.
    repetition: int = 0

    @property
    def is_finished(self) -> bool:
        return self.step < 0


#: The cursor for "this section is done".
FINISHED = Cursor(step=-1)


class Walk:
    """Movement over one section's steps, resolved for one size."""

    def __init__(self, steps: list[Step]) -> None:
        self.steps = steps

    # ---------------------------------------------------------------- where

    def step_at(self, cursor: Cursor) -> Step | None:
        if cursor.is_finished or cursor.step >= len(self.steps):
            return None
        return self.steps[cursor.step]

    def row_at(self, cursor: Cursor) -> Row | None:
        step = self.step_at(cursor)
        if step is None:
            return None
        if isinstance(step, RepeatBlock):
            if not step.rows:
                return None
            return step.rows[cursor.row_in_step % step.length]
        return step

    def repeat_at(self, cursor: Cursor) -> RepeatBlock | None:
        step = self.step_at(cursor)
        return step if isinstance(step, RepeatBlock) else None

    def is_last_row_of_repeat(self, cursor: Cursor) -> bool:
        block = self.repeat_at(cursor)
        return bool(block) and cursor.row_in_step == block.length - 1

    # --------------------------------------------------------------- moving

    def next(self, cursor: Cursor, *, leave_repeat: bool = False) -> Cursor:
        """One row on. `leave_repeat` means "I've repeated that enough"."""
        step = self.step_at(cursor)
        if step is None:
            return FINISHED

        if isinstance(step, RepeatBlock) and not leave_repeat:
            if cursor.row_in_step + 1 < step.length:
                return replace(cursor, row_in_step=cursor.row_in_step + 1)
            # Round again. This is the only move with no end in sight, and
            # that is correct: only the knitter can say when to stop.
            return Cursor(cursor.step, 0, cursor.repetition + 1)

        if cursor.step + 1 < len(self.steps):
            return Cursor(cursor.step + 1, 0, 0)
        return FINISHED

    def previous(self, cursor: Cursor) -> Cursor:
        """One row back, for frogging.

        Crossing back into an earlier repeat block lands on its last row with
        the repetition count reset, because how many times it was worked isn't
        recorded. The row number shown stays correct either way.
        """
        if cursor.is_finished:
            return self._end_of_step(len(self.steps) - 1)
        if cursor.row_in_step > 0:
            return replace(cursor, row_in_step=cursor.row_in_step - 1)
        if cursor.repetition > 0:
            block = self.repeat_at(cursor)
            return Cursor(cursor.step, (block.length - 1) if block else 0, cursor.repetition - 1)
        if cursor.step > 0:
            return self._end_of_step(cursor.step - 1)
        return cursor  # already at the very first row

    def _end_of_step(self, index: int) -> Cursor:
        if index < 0 or index >= len(self.steps):
            return Cursor()
        step = self.steps[index]
        last = step.length - 1 if isinstance(step, RepeatBlock) else 0
        return Cursor(index, max(0, last), 0)

    def cursor_for_row(self, row_number: int) -> Cursor:
        """Walk from the start to an absolute row number.

        Used for progress saved before cursors existed: the row number is the
        only record of where someone was, so we replay to find the step.
        """
        cursor = Cursor()
        for _ in range(max(0, row_number - 1)):
            cursor = self.next(cursor)
            if cursor.is_finished:
                break
        return cursor

    # ------------------------------------------------------------- previews

    def outline(self) -> list[OutlineEntry]:
        """The whole section written out, for reading rather than tracking.

        Rows are numbered until the first repeat block. After that they are
        not: a repeat ends when the knitting is long enough, so the row after
        it has no number anyone can know in advance. Saying so is better than
        printing a number that will be wrong.
        """
        out: list[OutlineEntry] = []
        number: int | None = 1

        for index, step in enumerate(self.steps):
            if isinstance(step, RepeatBlock):
                out.append(
                    OutlineRepeat(
                        until=step.until,
                        rows=[
                            OutlineRow(row=row, number=None, step=index, row_in_step=position)
                            for position, row in enumerate(step.rows)
                        ],
                        step=index,
                    )
                )
                # Past here nothing has a knowable row number.
                number = None
                continue

            out.append(OutlineRow(row=step, number=number, step=index, row_in_step=0))
            if number is not None:
                number += 1

        return out

    def upcoming(self, cursor: Cursor, row_number: int, count: int = 2) -> list[tuple[int, str]]:
        """The next few rows, assuming any repeat keeps going."""
        out: list[tuple[int, str]] = []
        walker, number = cursor, row_number
        for _ in range(count):
            walker, number = self.next(walker), number + 1
            row = self.row_at(walker)
            if row is None:
                break
            out.append((number, row.text))
        return out
