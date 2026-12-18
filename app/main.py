"""Rowkeeper — a knitting row tracker.

Identity comes from Cloudflare Access: the app verifies the signed assertion on
each request and takes the email from it. See app/auth.py. There is no login
page.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import auth, db, glossary, patterns, strings
from .patterns import Library, Pattern, PatternError
from .steps import Cursor

BASE_DIR = Path(__file__).resolve().parent

library = Library()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    library.seed_if_empty()
    yield


app = FastAPI(title=strings.APP_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")
templates.env.globals["s"] = strings


def current_user(request: Request) -> str:
    """The signed-in email, verified against Cloudflare Access.

    Anything unverifiable is a 403. Failing closed matters here: the container
    network is not a security boundary, so an unauthenticated request must
    never be served somebody's progress.
    """
    try:
        return auth.authenticated_email(request)
    except auth.AuthError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def get_pattern(pattern_id: str) -> Pattern:
    pattern = library.get(pattern_id)
    if not pattern:
        raise HTTPException(status_code=404, detail="No such pattern.")
    return pattern


def locate(pattern: Pattern, progress: db.Progress, size: str | None):
    """Resolve stored progress into (section, cursor).

    Progress saved before cursors existed has only a row number, so it is
    replayed through the steps to find the equivalent position.
    """
    section = pattern.section(progress.section_index).for_size(size)
    cursor = progress.cursor
    if cursor is None:
        cursor = section.walk.cursor_for_row(progress.row)
    return section, cursor


def tracker_context(
    pattern: Pattern,
    section_index: int,
    row: int,
    size: str | None,
    cursor: Cursor,
) -> dict:
    sized = pattern.section(section_index).for_size(size)
    block = sized.repeat_at(cursor)
    instruction = sized.instruction_for(cursor)
    return {
        "pattern": pattern,
        "section": sized,
        "section_index": section_index,
        "row": row,
        "size": size,
        "instruction": instruction,
        # The same text split into prose and tappable terms. Only the current
        # row gets this — the Coming up list stays plain, so there is one tap
        # target on screen rather than a page of them.
        "instruction_segments": glossary.segments(instruction or "", pattern.glossary),
        "stitches": sized.stitches_for(cursor),
        "upcoming": sized.walk.upcoming(cursor, row),
        "can_go_back": row > 1,
        # Inside an open-ended repeat the knitter needs a way to say "that's
        # long enough" — nothing else can know.
        "repeat": block,
        "repetition": cursor.repetition + 1 if block else None,
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = current_user(request)
    progress = db.all_progress(user)
    return templates.TemplateResponse(
        request,
        "index.html",
        {"patterns": list(library.all().values()), "progress": progress, "user": user},
    )


@app.get("/patterns/new", response_class=HTMLResponse)
def new_pattern_form(request: Request):
    current_user(request)
    return _pattern_form(request, "")


@app.post("/patterns/new", response_class=HTMLResponse)
async def create_pattern(
    request: Request,
    text: str = Form(""),
    replace: bool = Form(False),
    file: UploadFile | None = File(None),
):
    """Add a pattern by pasting its YAML or uploading the file."""
    current_user(request)

    if file is not None and file.filename:
        raw = await file.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return _pattern_form_error(
                request, text, "That file isn't text. Pattern files are UTF-8 YAML."
            )

    if not text.strip():
        return _pattern_form_error(request, text, "Paste a pattern or choose a file.")

    try:
        pattern = library.save(text, replace=replace)
    except PatternError as exc:
        return _pattern_form_error(request, text, str(exc))

    return RedirectResponse(f"/p/{pattern.id}", status_code=303)


def _pattern_form(
    request: Request, text: str, error: str | None = None, status_code: int = 200
) -> HTMLResponse:
    """The Add a pattern page. The spec version comes from the code, so the
    page and the decoder can't drift apart."""
    return templates.TemplateResponse(
        request,
        "new_pattern.html",
        {"text": text, "error": error, "spec_version": patterns.SPEC_VERSION},
        status_code=status_code,
    )


def _pattern_form_error(request: Request, text: str, message: str) -> HTMLResponse:
    """Re-show the form with the error and whatever they submitted intact."""
    return _pattern_form(request, text, error=message, status_code=422)


@app.get("/p/{pattern_id}", response_class=HTMLResponse)
def show_pattern(request: Request, pattern_id: str):
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    progress = db.get_progress(user, pattern_id)
    size = pattern.resolve_size(progress.size)

    # A multi-size pattern is unreadable until you say which size you're
    # knitting, so ask once before showing any rows.
    if pattern.has_sizes and size is None:
        return templates.TemplateResponse(
            request, "choose_size.html", {"pattern": pattern, "current": None}
        )

    _, cursor = locate(pattern, progress, size)
    return templates.TemplateResponse(
        request,
        "pattern.html",
        tracker_context(pattern, progress.section_index, progress.row, size, cursor),
    )


@app.get("/p/{pattern_id}/size", response_class=HTMLResponse)
def change_size_form(request: Request, pattern_id: str):
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    if not pattern.has_sizes:
        raise HTTPException(status_code=404, detail="This pattern has one size.")
    current = pattern.resolve_size(db.get_progress(user, pattern_id).size)
    return templates.TemplateResponse(
        request, "choose_size.html", {"pattern": pattern, "current": current}
    )


@app.post("/p/{pattern_id}/size")
def choose_size(request: Request, pattern_id: str, size: str = Form(...)):
    """Pick a size. Also how you change it later, from the pattern details."""
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    if size not in pattern.sizes:
        raise HTTPException(status_code=400, detail="That isn't a size of this pattern.")

    progress = db.get_progress(user, pattern_id)
    # Sizes change how many rows a piece has, so an old row number doesn't mean
    # the same thing in a new size. Start again rather than land someone on a
    # row that isn't where they are.
    changed = progress.size is not None and progress.size != size
    db.set_progress(
        user,
        pattern_id,
        0 if changed else progress.section_index,
        1 if changed else progress.row,
        size,
    )
    return RedirectResponse(f"/p/{pattern_id}", status_code=303)


@app.post("/p/{pattern_id}/advance")
def advance(request: Request, pattern_id: str, direction: str = Form("next")):
    """Move one row forward or back, then re-render just the tracker."""
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    progress = db.get_progress(user, pattern_id)
    size = pattern.resolve_size(progress.size)
    section, cursor = locate(pattern, progress, size)
    section_index, row = progress.section_index, progress.row

    if direction == "back":
        if row > 1:
            cursor, row = section.walk.previous(cursor), row - 1
    else:
        # `leave` means the knitter has decided an open-ended repeat is done.
        moved = section.walk.next(cursor, leave_repeat=(direction == "leave"))
        row += 1
        if moved.is_finished and section_index + 1 < len(pattern.sections):
            section_index, cursor, row = section_index + 1, Cursor(), 1
        else:
            cursor = moved

    db.set_progress(user, pattern_id, section_index, row, size, cursor)

    # htmx swaps the tracker in place. Without it — JavaScript off, or a tap
    # that beat the script loading — the browser does a plain form POST, and
    # answering that with a bare fragment strands it on a page with no shell
    # and no way back. Send it to the real page instead.
    if "HX-Request" not in request.headers:
        return RedirectResponse(f"/p/{pattern_id}", status_code=303)

    return templates.TemplateResponse(
        request,
        "_tracker.html",
        tracker_context(pattern, section_index, row, size, cursor),
    )


@app.post("/p/{pattern_id}/finish-repeat")
def confirm_finish_repeat(request: Request, pattern_id: str):
    """Ask before leaving an open-ended repeat.

    Nothing can verify a measurement for the knitter, so instead of acting
    straight away this shows what they are leaving and what comes next, and
    makes them say yes. Tapping it by accident costs one tap, not a ripped-out
    cuff.
    """
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    progress = db.get_progress(user, pattern_id)
    size = pattern.resolve_size(progress.size)
    section, cursor = locate(pattern, progress, size)

    block = section.repeat_at(cursor)
    if block is None:
        # Not in a repeat — nothing to confirm, so just show where they are.
        return _tracker_response(request, pattern, progress, size, cursor)

    next_row = section.next_step_after(cursor)
    following = (
        pattern.section(progress.section_index + 1).for_size(size)
        if next_row is None and progress.section_index + 1 < len(pattern.sections)
        else None
    )
    context = {
        "pattern": pattern,
        "section": section,
        "repeat": block,
        "repetition": cursor.repetition + 1,
        "row": progress.row,
        "size": size,
        "next_row": next_row,
        "following_section": following,
    }
    template = "_confirm_finish.html" if _is_htmx(request) else "confirm_finish.html"
    return templates.TemplateResponse(request, template, context)


def _is_htmx(request: Request) -> bool:
    return "HX-Request" in request.headers


def _tracker_response(request: Request, pattern, progress, size, cursor):
    return templates.TemplateResponse(
        request,
        "_tracker.html" if _is_htmx(request) else "pattern.html",
        tracker_context(pattern, progress.section_index, progress.row, size, cursor),
    )


@app.get("/p/{pattern_id}/tracker", response_class=HTMLResponse)
def tracker(request: Request, pattern_id: str):
    """The tracker on its own. Used to back out of the confirm screen."""
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    progress = db.get_progress(user, pattern_id)
    size = pattern.resolve_size(progress.size)
    _, cursor = locate(pattern, progress, size)
    return _tracker_response(request, pattern, progress, size, cursor)


@app.get("/p/{pattern_id}/full", response_class=HTMLResponse)
def full_pattern(request: Request, pattern_id: str):
    """The whole pattern written out, for reading ahead or checking back.

    Separate from the tracker on purpose: the tracker shows one row because
    that is what stops you losing your place. This is the other thing a
    knitter wants — the shape of the whole piece — and it is a different page
    rather than a longer one.
    """
    user = current_user(request)
    pattern = get_pattern(pattern_id)
    progress = db.get_progress(user, pattern_id)
    size = pattern.resolve_size(progress.size)

    if pattern.has_sizes and size is None:
        return templates.TemplateResponse(
            request, "choose_size.html", {"pattern": pattern, "current": None}
        )

    _, cursor = locate(pattern, progress, size)
    sized_sections = [
        (section.for_size(size), index) for index, section in enumerate(pattern.sections)
    ]
    return templates.TemplateResponse(
        request,
        "full_pattern.html",
        {
            "pattern": pattern,
            "size": size,
            "sections": sized_sections,
            # Whether to explain why rows stop being numbered. Worked out here
            # rather than in the template, where a wrong answer is silent.
            "has_repeats": any(section.is_endless for section, _ in sized_sections),
            # So "you are here" can be marked without the page pretending to
            # be a tracker. Only the section being worked gets a mark.
            "here_section": progress.section_index,
            "here_step": cursor.step,
            "here_row_in_step": cursor.row_in_step,
        },
    )


@app.get("/p/{pattern_id}/term/{term}", response_class=HTMLResponse)
def explain_term(request: Request, pattern_id: str, term: str):
    """What an abbreviation means, for the toast.

    A term this pattern doesn't define renders nothing, which is also how the
    toast is dismissed — the region is swapped with an empty response. Only a
    hand-edited URL can ask for an unknown term, so there is nothing to
    apologise for.
    """
    current_user(request)
    pattern = get_pattern(pattern_id)
    found = glossary.define(pattern.glossary, term)
    return templates.TemplateResponse(
        request,
        "_toast.html",
        {
            "pattern": pattern,
            "term": found[0] if found else None,
            "definition": found[1] if found else None,
        },
    )


@app.post("/p/{pattern_id}/reset")
def reset(request: Request, pattern_id: str):
    """Back to row 1. Keeps the chosen size — only the rows start over."""
    user = current_user(request)
    get_pattern(pattern_id)
    size = db.get_progress(user, pattern_id).size
    db.set_progress(user, pattern_id, 0, 1, size)
    return RedirectResponse(f"/p/{pattern_id}", status_code=303)


@app.get("/healthz")
def healthz():
    return {"ok": True, "patterns": len(library.all())}
