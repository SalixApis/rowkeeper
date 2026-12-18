# Rowkeeper — agent instructions

A knitting row tracker. It shows a pattern, shows which row you are on, and
moves forward or back. It runs in a small Docker container behind a Cloudflare
tunnel, alongside other services on a private home server.

## Ground rules

**Never commit or push without approval.** This is a public repo. Make the
change, summarize it, and wait for a yes. No exceptions, including docs and
"obvious" fixes.

**Keep the public files clean.** Brainstorming, options, rejected ideas and
half-decisions go in `notes/`, which is gitignored. `docs/` is for finished
documentation only — right now that is the pattern spec. When in doubt, write
it to `notes/`.

**Be concise and decide.** Recommend one option with a short reason rather
than presenting a menu of alternatives, then let the maintainer validate it.

**Stay small.** The app is a pattern viewer and a row counter. It will not
grow much past that. Push back on scope instead of absorbing it.

## Shape of the thing

- **Stack:** Python 3.11, FastAPI, Jinja templates, htmx. SQLite on a named
  volume. No JS build step and no SPA — each tap is a small HTML swap, which
  keeps it fast on a phone.
- **Primary device is an iPhone.** Design for thumbs first; other screens
  should work but do not drive decisions.
- **Identity: verify the Access JWT, never trust the email header.** The app
  checks the signature on `Cf-Access-Jwt-Assertion` against the team certs
  endpoint and takes the email from the verified claims. Do not "simplify"
  this back to reading `Cf-Access-Authenticated-User-Email`: the container
  network is not a security boundary, so anything on it can forge that header,
  and it is missing entirely on requests from the host or WSL2. Still no login
  page, no OIDC, no sessions. Anything unverifiable is a 403.
- **The pattern format is versioned.** `spec:` in each file, `SPEC_VERSION` in
  `app/patterns.py`, documented in `docs/PATTERN-SPEC.md`. Changing what an
  existing field means requires bumping the version and adding a section to
  that doc, in the same commit. A file from another spec is refused with an
  explanation — never read under the wrong rules, never silently coerced.
- **Patterns are data, not code.** They live on the data volume at
  `ROWKEEPER_PATTERN_DIR`, never in this repo and never baked into the image.
  `examples/` holds one worked example, seeded into an empty directory on first
  boot. Patterns are added through the app or by dropping a file in, and are
  picked up without a restart. Validate before writing — a bad paste must not
  break a pattern someone is part-way through.
- Progress must survive restarts and follow the user across devices.
- Going *back* a row (frogging) must be hard to hit by accident — a mode or a
  deliberate second action, not a button next to "row complete".
- Some patterns are collections of sub-patterns stitched together. Do not
  design a data shape that makes that impossible.
- **Rows are stored fully expanded, per size.** Patterns are machine-converted,
  never written by hand, so prefer verbose and repetitive data over clever
  indirection — no `ref:` between sections, no inline size placeholders. Size
  changes row *counts*, not just numbers, which is why a single templated row
  list cannot work.
- **A section is a list of steps, not a list of rows.** A step is one row or a
  `repeat` block worked until something is true in the real world. Position is
  a cursor (step, row within it, repetition), and the row number is counted
  alongside. See `app/steps.py` — that is where the only real logic lives.
- **Never end a repeat on the app's say-so.** Repeats end on measurements the
  app cannot observe, so only the knitter decides, and the app confirms before
  acting. Do not add row-count guesses from gauge, timers, or any other
  heuristic for leaving a repeat.
- **Knitting knowledge lives in the conversion skill, not the app.** What
  `K2tog` means, and that `kf&b` is the same stitch as `Kfb`, belong to
  `.claude/skills/pattern-to-spec/` — it already has to judge what every row
  does. It normalizes abbreviations and writes a `glossary:` into the pattern
  file; `app/glossary.py` only finds terms a pattern already declares, and the
  tracker makes them tappable. Do not "helpfully" move a stitch dictionary into
  Python: it would put knitting in the row counter and make translating the
  definitions a code change instead of a data change.
- **Known gap: charts.** Some patterns are mostly an image, with no text for a
  given round. Needs the chart stored next to the pattern with the current row
  marked. See `notes/schema-gaps-mittens.md`.

## Conventions

- Keep user-facing strings and colours in one place. A theme layer is planned
  (see `notes/BACKLOG.md`), and it should be a swap rather than a hunt.
- Match the host server's house style for deployment: no published ports,
  named volumes, pinned image tags, everything configurable via `.env`.
- **Keep deployment details out of this repo.** Hostnames, network names,
  backup script names and team domains belong in the private server repo and
  in `notes/`, not in files that get published. Use placeholders here.
