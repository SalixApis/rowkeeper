"""Every user-facing string, in one place.

A Star Trek theme layer is planned (see notes/BACKLOG.md). Keeping the wording
here means that theme is a swap of this file, not a hunt through templates.
"""

APP_NAME = "Rowkeeper"
TAGLINE = "Where you are in the pattern."

PATTERN_LIST_HEADING = "Patterns"
NOT_STARTED = "Not started"
IN_PROGRESS = "Row {row}"

CURRENT_ROW = "Row {row}"
ROW_COMPLETE = "Row complete"
COMING_UP = "Coming up"
FINISHED = "Finished"
STITCH_COUNT = "You should have {count} stitches"
STITCH_COUNT_ONE = "You should have 1 stitch"

TERM_DISMISS = "Got it"

REPEAT_ROUND = "Repetition {n}"
FINISH_REPEAT = "That's long enough — move on"
CONFIRM_FINISH_HEADING = "Finished repeating?"
CONFIRM_FINISH_CHECK = "Check before you move on:"
CONFIRM_FINISH_UNTIL = "You should have worked until {until}."
CONFIRM_FINISH_ROWS = "You've worked this {n} times, up to row {row}."
CONFIRM_NEXT_IS = "Next comes:"
CONFIRM_NEXT_SECTION = "That finishes {name}. Next is {next}."
CONFIRM_FINISHES_PATTERN = "That finishes {name}, and the pattern."
CONFIRM_YES = "Yes, move on"
CONFIRM_NO = "Not yet — keep repeating"

CHOOSE_SIZE = "Which size are you knitting?"
CHOOSE_SIZE_HELP = (
    "The rows differ by size, so pick one before you start. You can change it "
    "later, but changing it starts the piece again."
)
SIZE_LABEL = "Size {size}"
CHANGE_SIZE = "Change size"
CHANGE_SIZE_WARNING = "Changing size starts the piece again from row 1."

FULL_PATTERN = "Read the whole pattern"
FULL_PATTERN_HELP = (
    "Every row, in order. Reading only — tapping here doesn't move your place."
)
FULL_PATTERN_BACK = "Back to where I am"
FULL_PATTERN_HERE = "You are here"
FULL_REPEAT_HEADING = "Repeat these {n} rows until {until}"
FULL_REPEAT_HEADING_ONE = "Repeat this row until {until}"
FULL_AFTER_REPEAT = (
    "Rows after a repeat have no number: it ends when the knitting is long "
    "enough, so how many rows you'll have worked by then isn't knowable."
)
FULL_FINISH = "To finish: {finish}"

FROG_MODE = "Frogging mode"
FROG_HINT = "Turn this on to go back a row."
GO_BACK = "Back to row {row}"

REPEAT_UNTIL = "Repeating until {until}"
AT_START = "You're at the first row."

ADD_PATTERN = "Add a pattern"
ADD_PATTERN_HELP = (
    "Paste the pattern's YAML, or choose a .yaml file. It is checked before "
    "it is saved, so a mistake here can't break the patterns you're knitting."
)
SPEC_NOTE = (
    "This copy of Rowkeeper reads pattern spec v{version}. Start the file with "
    "`spec: {version}` — a pattern written for a different spec is refused "
    "rather than read under the wrong rules."
)
FIELDS_SUMMARY = "Every field you can use"
FIELDS_HELP = (
    "The full list. A field spelled any other way is ignored rather than "
    "refused, so check the spelling against this if something doesn't show up."
)
FIELDS_REQUIRED = "Required"
FIELDS_OPTIONAL = "Optional"

FIELDS_PATTERN_HEADING = "On the pattern"
#: (name, required, what it is). Kept beside the rest of the copy; a test
#: checks these names against docs/PATTERN-SPEC.md so the two cannot drift.
FIELDS_PATTERN = (
    ("id", True, "Lowercase letters, numbers and hyphens. Becomes the filename and the URL."),
    ("name", True, "What the knitter sees in the pattern list."),
    ("sections", True, "The pieces, in the order they're worked. At least one."),
    ("spec", False, "Which pattern spec the file is written for."),
    ("sizes", False, "List of size names. Leave out for a one-size pattern."),
    ("designer", False, "Who wrote it."),
    ("source", False, "Where it came from. Shown as a link."),
    ("skill_level", False, "The designer's own rating, e.g. Easy."),
    ("measurements", False, "Finished size, as the pattern states it."),
    ("gauge", False, "Stitches and rows to the inch, as the pattern states it."),
    ("materials", False, "List of lines — yarn, needles, notions."),
    ("notes", False, "List of lines shown before you start."),
    ("glossary", False, "Abbreviations used here, mapped to what they mean. Tappable in the row."),
)

FIELDS_SECTION_HEADING = "On each section"
FIELDS_SECTION = (
    ("id", True, "Unique within the pattern."),
    ("rows", True, "The steps. A list, or a mapping of size to list."),
    ("name", False, "Shown when a pattern has more than one section. Defaults to the id."),
    ("finish", False, "Shown when the section is done, e.g. Cast off."),
    ("repeat", False, "The older trailing-repeat form. Prefer a repeat block inside rows."),
)

FIELDS_ROW_HEADING = "What a row can be"
FIELDS_ROW = (
    ("a line of text", "The instruction, written as the pattern says it."),
    ("text + stitches", "The same, plus the count you should have after it."),
    ("repeat: until + rows", "Rows cycled until something real is true. You decide when."),
)

EXAMPLE_SUMMARY = "What a pattern looks like"
EXAMPLE_HELP = "A complete, valid pattern. Copy it and change the words."
EXAMPLE_NOTE_REPEAT = (
    "A `repeat` block has no row count — it cycles until the thing in `until` "
    "is true, and you tell Rowkeeper when that is."
)
EXAMPLE_NOTE_STITCHES = (
    "`stitches` is the count you should have after that row. It is shown as a "
    "check, not as something to knit."
)
EXAMPLE_NOTE_SECTIONS = (
    "Each section is a piece — a brim, a sleeve, a front. Each starts at row 1."
)
EXAMPLE_NOTE_GLOSSARY = (
    "`glossary` is what each abbreviation means. Those words become tappable in "
    "the row you're on, so you can check one without losing your place."
)
PASTE_LABEL = "Pattern YAML"
FILE_LABEL = "…or choose a file"
REPLACE_LABEL = "Replace the pattern if one with the same id already exists"
REPLACE_WARNING = "Everyone tracking that pattern keeps their row number."
SAVE_PATTERN = "Save pattern"
SAVE_FAILED = "That pattern wasn't saved."
