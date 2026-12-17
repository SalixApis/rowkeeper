# Rowkeeper

A knitting row tracker, self-hosted behind a Cloudflare tunnel.

It shows one pattern, which row you are on, and a big button for finishing a
row. Progress follows you across devices. That is the whole app.

## Run it locally

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

$env:ROWKEEPER_DB = "$PWD\.local\dev.db"
$env:ROWKEEPER_PATTERN_DIR = "$PWD\.local\patterns"
$env:ROWKEEPER_DEV_USER = "you@example.com"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8099
```

Then open <http://127.0.0.1:8099>. Tests: `.\.venv\Scripts\python.exe -m pytest`.

## How it fits together

| Path | What it does |
|---|---|
| `app/main.py` | Routes. Ten of them, plus a health check. |
| `app/steps.py` | The row engine: steps, repeat blocks, and the cursor. |
| `app/patterns.py` | Loads and validates pattern YAML. |
| `app/db.py` | One SQLite table: who is where in what. |
| `app/auth.py` | Verifying the Cloudflare Access assertion. |
| `app/strings.py` | Every user-facing string, in one place. |
| `app/templates/` | `_tracker.html` is the screen that matters. |
| `examples/` | One example pattern. Real ones live on the volume. |

## Identity

There is no login page. Cloudflare Access authenticates people before the
request reaches the app, and the app **verifies the signed assertion** on the
`Cf-Access-Jwt-Assertion` header (or the `CF_Authorization` cookie): signature
against the team's certs endpoint, `aud` matching this app's tag, `exp`/`nbf`
in range, issuer matching the team. The email comes out of the verified token.

It deliberately does **not** trust `Cf-Access-Authenticated-User-Email`. The
container network is not a security boundary, so anything on it could set that
header to any address, and the header is absent entirely on requests arriving
from the host or WSL2. See [app/auth.py](app/auth.py).

Anything missing or unverifiable is a 403, including an unconfigured `AUD` — a
deploy that forgets its config refuses to serve rather than serving everyone.
`/healthz` is the one route that needs no identity, for the container
healthcheck.

Signing keys are fetched on demand and never pinned: Access serves two and
rotates them, so an unknown key id triggers one re-fetch (rate-limited to once
a minute so junk tokens can't become a stream of outbound requests).

## Patterns

**Patterns are data, not code.** They live in `ROWKEEPER_PATTERN_DIR`
(`/data/patterns`, inside the same volume as the database), so they are not in
this repo and not in the image. Add one through **Add a pattern** in the app —
paste the YAML or upload a `.yaml` file — or drop a file straight into the
directory. Either way it appears without a restart.

`examples/` holds exactly one pattern, as a worked example of the format. It is
copied into an empty pattern directory on first boot so a new install isn't
blank; delete it and it stays deleted.

Anything submitted is validated before it is written, and the write goes to a
temporary file that is moved into place, so a bad paste can't break the
patterns you are part-way through. A single unreadable file in the directory is
skipped rather than taking the app down.

The file format — every field, the rules, and what happens when they are
broken — is **[docs/PATTERN-SPEC.md](docs/PATTERN-SPEC.md)**. The short version:

- A pattern is one YAML file of **sections** (back, sleeve, neckband), each a
  list of **steps**.
- A step is a row, a row with a stitch count, or a **repeat block** that cycles
  until something is true in the real world — *"until the cuff measures 2
  inches"*. Repeats have no row count, and only the knitter can end one.
- Patterns written for several sizes store their rows **expanded per size**,
  because sizes change row counts and not just the numbers inside a row.

Every file declares the spec it was written for:

```yaml
spec: 1
```

This build reads v1 only. A file from another spec is refused with an
explanation rather than being read under the wrong rules — see the spec doc.

## Deploying

The server pulls a published image rather than building from source, so
releasing is: tag a commit `v0.1.0` and push the tag. CI runs the tests and
publishes `ghcr.io/<owner>/rowkeeper:v0.1.0`; point `ROWKEEPER_TAG` at it.

The container listens on **8000**, mounts one volume at `/data` (database *and*
patterns), and publishes no ports — it is reached through the tunnel.

What the host needs to provide:

- A **self-hosted Cloudflare Access application** on the hostname, with a
  policy for whoever should get in. Not a SaaS app — the container only needs
  the signed assertion on the request, not OIDC.
- `ROWKEEPER_ACCESS_AUD` set to that application's AUD tag, and
  `ROWKEEPER_ACCESS_CERTS_URL` set to the team's certs endpoint. Without both,
  every request is refused.
- A tunnel route to `rowkeeper:8000`.
- A named volume at `/data`, included in whatever backs the server up. Stop the
  container during the backup: SQLite with a WAL cannot be archived open.

Verify from inside the container network rather than from a browser, because a
browser carries an Access session and will hide a failure to authenticate:

```powershell
docker run --rm --network <edge-network> alpine:3 `
  wget -qO- http://rowkeeper:8000/healthz          # expect {"ok":true,...}
docker run --rm --network <edge-network> alpine:3 `
  wget -qO- http://rowkeeper:8000/                 # expect 403
```

If `/` returns the app there, it is failing open and must not stay up.

## Not built yet

**Charts.** Some patterns are mostly a picture — *"Cont working Chart I until
rnd 27 has been completed"* — and there is no text for round 30 at all. That
needs the chart stored alongside the pattern with the current row marked, so
it is a feature rather than a schema change.

Other deferred decisions, and the reasoning behind the format, are in `notes/`,
kept out of git on purpose.

## Licence

[MIT](LICENSE). The bundled example pattern is a published Bernat pattern,
linked to its source and included as a worked example of the file format; the
MIT licence covers this software, not the pattern designs you load into it.
