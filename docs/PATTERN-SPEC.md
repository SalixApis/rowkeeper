# Rowkeeper pattern spec

**Current version: 1**

A pattern is a single UTF-8 YAML file, at most 256 KB. One file is one pattern,
named after its `id`.

Patterns are expected to be produced by a conversion tool, not typed by hand,
so the format prefers being verbose and literal over being clever. There is no
cross-referencing between sections and no templating inside a row: where two
sizes knit different rows, both are written out in full.

---

## Versioning

Every file declares the spec it was written for:

```yaml
spec: 1
```

This build reads **v1 only**. Anything else is refused with an explanation
rather than a crash or, worse, a confident misreading:

| Situation | What happens |
|---|---|
| `spec` matches | Loads normally. |
| `spec` is newer than this build | Refused: *"Sorry — this pattern is written for pattern spec v2, and this copy of Rowkeeper only reads up to v1. Update Rowkeeper, or save the pattern for the older spec."* |
| `spec` is older than this build still reads | Refused: *"…no longer reads. It needs converting to v1."* |
| `spec` isn't a whole number | Refused, with the offending value quoted back. |

The check runs **before any other validation**, because a file from another
spec can look valid field by field and still mean something different.

Uploading a mismatched file shows the message on the Add a pattern page. A
mismatched file already sitting in the pattern directory is skipped, the other
patterns still load, and the reason goes to the log:

```
rowkeeper: skipped mittens.yaml: Sorry — this pattern is written for pattern
spec v2, and this copy of Rowkeeper only reads up to v1. …
```

### When to bump

Bump when an older decoder would read a newer file **wrongly**. Adding an
optional field that older decoders harmlessly ignore does not need a bump;
changing what an existing field means always does.

Raise `OLDEST_READABLE_SPEC` only when dropping support for an old version —
which means every file still at that version must be converted first.

Both constants are in `app/patterns.py`, beside the code that checks them.

---

## Version 1

### Pattern

| Field | Required | What it is |
|---|---|---|
| `spec` | no | Spec version. Assumed `1` if absent. |
| `id` | **yes** | Lowercase letters, numbers and hyphens, 2–80 characters. Becomes the filename and the URL, so it cannot contain `/`, `\` or `..`. |
| `name` | **yes** | Shown to the knitter. |
| `sizes` | no | List of size names. Omit for a one-size pattern. |
| `sections` | **yes** | Non-empty list. |
| `designer`, `source`, `skill_level`, `measurements`, `gauge` | no | Shown under Pattern details. `source` renders as a link. |
| `materials`, `notes` | no | Lists of lines, shown under Pattern details. |
| `glossary` | no | Abbreviations this pattern uses, mapped to what they mean. See below. |

### Sections

A section is one piece of knitting — a cardigan has a back, two fronts, two
sleeves and a neckband. They are worked in the order listed, only the current
one is ever on screen, and each starts again at row 1.

| Field | Required | What it is |
|---|---|---|
| `id` | **yes** | Unique within the pattern. |
| `name` | no | Shown when a pattern has more than one section. Defaults to `id`. |
| `rows` | **yes** | The steps. A list, or a mapping of size to list. |
| `finish` | no | Shown when the section is complete, e.g. `Cast off.` |
| `repeat` | no | The older trailing-repeat form. See below. |

### Rows

`rows` is a list of **steps**, worked in order. A step is one of:

**A row, as a string:**

```yaml
- "K1. *P1. K1. Rep from * to end of row."
```

**A row with a stitch count** — the designer's checkpoint, shown as a check
("You should have 64 stitches"), not as something to do:

```yaml
- text: "With MC, *K7. M1. Rep from * around."
  stitches: 64
```

**A repeat block** — rows cycled until something is true in the real world:

```yaml
- repeat:
    until: 'the cuff measures 2½" [6 cm]'
    rows:
      - "*With MC, K2. With A, K2. Rep from * around."
      - "*With MC, K2. With A, P2. Rep from * around."
```

`until` is required and shown to the knitter verbatim, so write it as the
pattern says it. Only the knitter can end a repeat — Rowkeeper never guesses a
row count from gauge — so the tracker offers a second button and confirms
before moving on. Row numbers keep counting through a repeat.

Repeat blocks **cannot nest**, and a section cannot use both repeat blocks and
the older `repeat` field.

Rows written as "4th and alt rows" must be expanded so every row number has its
own entry, and "dec every alt row 6 times" written out as the rows it means.
That expansion is the conversion tool's job.

### Sizes

Omit `sizes` for a one-size pattern. Otherwise list them in the designer's
order:

```yaml
sizes: ["XS/S", "M", "L", "XL", "2/3XL"]
```

Where every size knits the same rows, `rows` is a plain list. Where they
differ it is a mapping, and **every** size must be present:

```yaml
sections:
  - id: ribbing
    rows:                         # shared by all sizes
      - "K1. *P1. K1. Rep from * to end of row."
  - id: back
    rows:
      "XS/S":  ["Cast on 85 sts.", "…"]
      "M":     ["Cast on 93 sts.", "…"]
      "L":     ["Cast on 101 sts.", "…"]
      "XL":    ["Cast on 107 sts.", "…"]
      "2/3XL": ["Cast on 115 sts.", "…"]
```

A missing size is an error rather than a fallback, because falling back would
knit somebody the wrong garment. Sizes change row *counts*, not just the
numbers inside a row, which is why each is written out in full.

The knitter picks a size the first time they open the pattern. Changing it
later restarts the piece, since row 3 of M is not row 3 of L.

### Glossary

A knitter who blanks on `K2tog` mid-row should not have to leave the row to
find out what it means. `glossary` maps each abbreviation the pattern uses to a
sentence or two of plain English:

```yaml
glossary:
  Kfb: >-
    Knit into the front of the stitch, then into the back of the same stitch
    before sliding it off. You end up with one more stitch than you started
    with.
  K2tog: >-
    Put the needle through two stitches at once and knit them as if they were
    one. You end up with one fewer stitch than you started with.
```

Rowkeeper finds these terms in the current row's text and makes them tappable:
longest key first, so `K2tog` is never read as `K2`, and never inside a longer
word, so `st` does not light up inside `sts`. Matching ignores capitals, and
the glossary's own spelling is what gets shown. Rows themselves stay plain
prose — there is no markup in the row text, and none is wanted.

Two rules:

- **Only the terms this pattern uses.** A glossary is not a dictionary. The
  conversion tool writes the ones that appear in the converted rows and no
  others.
- **Never a guess.** An abbreviation nobody can define confidently is left out
  rather than explained wrongly — a knitter will act on what it says.

Working out what an abbreviation means, and rewriting a designer's `kf&b` or
`K1f&b` into one house spelling, is the conversion tool's job. Rowkeeper only
looks up what a file already declares.

### The older repeat form

Version 1 also accepts a single trailing repeat declared on the section, by row
number:

```yaml
rows: ["Kfb. K1.", "K2. Kfb.", "…"]
repeat:
  from_row: 12
  to_row: 13
  until: 'work across the longer side edge measures 70" [178 cm]'
```

It is folded into a repeat block over those rows on load, which means the same
thing — the first pass through rows 12–13 *is* the first repetition. Rows after
`to_row` are reached once the knitter ends the repeat.

Prefer repeat blocks in new files. This form cannot express more than one
repeat, or a repeat anywhere but the end.

---

## A complete example

```yaml
spec: 1
id: bernat-knit-triangle-shawl
name: Knit Triangle Shawl
designer: Bernat
source: https://www.yarnspirations.com/products/bernat-knit-triangle-shawl
skill_level: Easy
measurements: Approx 16" [40.5 cm] deep x 70" [178 cm] long
gauge: 13 sts and 26 rows = 4" [10 cm] in garter st

materials:
  - Bernat Pop! (5 oz/140 g; 280 yds/256 m) — Paisley Pop (84009), 2 balls
  - Size U.S. 8 (5 mm) circular knitting needle, 36" [90 cm] long

notes:
  - Cast on 2 sts before row 1.

glossary:
  K1: Knit one stitch.
  K2: Knit two stitches, one after the other.
  K4: Knit four stitches, one after the other.
  Kfb: >-
    Knit into the front of the stitch, then into the back of the same stitch
    before sliding it off. You end up with one more stitch than you started
    with.
  K2tog: >-
    Put the needle through two stitches at once and knit them as if they were
    one. You end up with one fewer stitch than you started with.
  st: A single stitch.
  sts: Stitches.

sections:
  - id: shawl
    name: Shawl
    rows:
      - "Kfb. K1."
      - "K2. Kfb."
      - repeat:
          until: 'work across the longer side edge measures 70" [178 cm]'
          rows:
            - "Knit to last st. Kfb."
            - "Kfb. Knit to last 6 sts. Slip marker. K2tog. K4."
    finish: Cast off.
```

---

## Version history

### v1 — 2026-12-17

The first spec. Sections of steps; a step is a row, a row with a stitch count,
or a repeat block ending on a real-world condition; optional sizes with rows
written out per size; the older trailing `repeat` form.

**Optional `glossary` added 2026-12-17, without a version bump.** By the rule
above, an optional field that older decoders harmlessly ignore is additive: a
v1 file written before it simply has no tappable terms, which is how every
pattern behaved until now.

### Known gap in v1

**Charts.** Colourwork and cable charts that exist only as images have no
representation, so a pattern saying *"Cont working Chart I until rnd 27 has
been completed"* cannot be fully converted. Supporting them will mean files
alongside the YAML — expect a version bump.
