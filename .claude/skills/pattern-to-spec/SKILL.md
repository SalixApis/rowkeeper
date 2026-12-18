---
name: pattern-to-spec
description: Use when converting a published knitting pattern into a Rowkeeper pattern file — a yarn-company page, a PDF, a photographed leaflet, or pasted pattern text that needs to become spec-compliant YAML. Also use when checking or fixing an existing pattern file's rows or glossary.
---

# Pattern to spec

Turn a published knitting pattern into a Rowkeeper pattern file.

A knitter is going to follow this file row by row, one row at a time, with no
way to see the original. Anything lost or guessed here is something they knit
wrongly and rip out. Converting is therefore careful, slow work, and the right
move whenever something is unclear is to stop and ask rather than produce a
plausible file.

## The format

**`docs/PATTERN-SPEC.md` in this repo is the authority.** Read it before
converting. Do not work from memory of it, and do not restate its field tables
here or in a summary — a second copy is a copy that goes stale.

Check the `spec:` version it declares and write that.

## What the conversion has to do

The spec names these as this tool's job, because a file is read literally and
the app does no expanding of its own:

- **Write out every row.** "4th and alt rows: knit" becomes an entry for row 4,
  row 6, row 8 — each with its own instruction. "Dec every alt row 6 times"
  becomes the six rows it means, with the plain rows between them.
- **Write out every size in full.** Where sizes knit different rows, each size
  gets its own complete list. Never a placeholder, never "as for M but…".
  Sizes change row *counts*, not just the numbers inside a row.
- **Keep the designer's wording** in the rows. Normalize the abbreviations (see
  below), but do not rewrite the sentence, reorder it, or improve it.
- **Keep `until` verbatim.** A repeat ends on something only the knitter can
  see — `'the cuff measures 2½" [6 cm]'` — so it is written as the pattern
  says it, in both units if the pattern gives both.

## Abbreviations

**`references/stitches.md` is the house vocabulary.** Every abbreviation in
the converted rows is rewritten to the canonical form in that table, whatever
spelling the designer used — `kf&b`, `K1f&b` and `k1 f&b` all become `Kfb`.

Then write a pattern-level `glossary:` containing **only the terms that appear
in the converted rows**. A glossary is not a dictionary; an entry for a stitch
this pattern never works is noise in a file a human may have to read.

Two rules that matter more than finishing:

- **An abbreviation not in the reference stops the conversion.** Say which
  term, quote the row it is in, and ask. Do not infer a definition from
  context, and do not fall back to a general knowledge of knitting — a
  confidently wrong definition is worse than no definition, because the knitter
  will act on it.
- **If the stitch is real and simply missing from the reference, add it there
  first**, with its aliases, then use it. The reference grows as patterns get
  converted; that is expected.

Definitions are one or two sentences, second person, and must not use another
abbreviation inside them. If a definition needs `K2tog` to explain itself, it
is not finished.

## Before handing the file over

- It parses: `python -c "from app.patterns import parse_yaml; parse_yaml(open('FILE').read())"`.
- Every row has at least one glossary term, or a reason it doesn't.
- No glossary entry is unused.
- The row count matches the pattern's own count where it gives one, and the
  `stitches:` checkpoints match the designer's stitch counts.

## What cannot be converted

**Charts.** A pattern whose rounds exist only as a grid image — *"Cont working
Chart I until rnd 27 has been completed"* — has no representation in v1. Say so
plainly and stop. Do not transcribe a chart into prose rows and present it as
a faithful conversion, and do not drop the charted section and convert the
rest as though the pattern were complete.

Anything else the spec has no field for gets the same treatment: name the gap,
don't paper over it.
