"""Deterministic PII scrubbing, applied immediately before any free text
reaches the model gateway (gateway.complete()) -- the MVP Plan's own
Section 7 requirement ("PII scrubbing before anything reaches the hosted
model... the same redaction approach built for Daystar"), which until now
was never actually implemented anywhere in this codebase (confirmed via a
project-wide grep for redact|scrub|pseudonym|PII returning zero results,
2026-12-04). The referenced Daystar approach was never actually confirmed
built there either -- it's named in that project's own notes only as an
intention -- so this module is a fresh, lean implementation scoped to what
THIS project's gateway call sites actually carry, not a port.

DELIBERATELY NOT a NER/ML model: everything that flows into a
gateway.complete() call in this project is short, teacher- or
trainee-authored free text (a lesson-plan query, a TPAD evidence note, a
roleplay transcript line) -- not long-form documents where a statistical
NER model would earn its keep. A heavier dependency here would add latency
to every single model call and introduce its own silent-failure mode (a
missed name is a missed name whether a regex or a model missed it, but a
model is much harder to test and audit for exactly that). Two deterministic
passes instead:

  1. KNOWN-IDENTIFIER SCRUB (redact_known): strips names/ids the caller
     already has on hand (the teacher's own full_name, tsc_no) by exact,
     case-insensitive match. No guessing involved -- if the code already
     knows a given string is a real identifier, there's nothing to detect.

  2. PATTERN SCRUB (redact): a conservative pass for things the caller does
     NOT already know about -- a TSC/ID-number-shaped string (fixed shape,
     so a regex is enough) and a capitalized-proper-noun heuristic for names
     typed into free text with no prior record (e.g. a learner's name
     mentioned in an evidence note or roleplay transcript line).

This is a best-effort compliance control, not a guarantee. It will miss a
name written in lowercase, or one that happens to open a sentence (see
_maybe_redact's own note). False positives (an unrelated capitalized word
redacted) are an accepted, visible cost; false negatives are the actual
risk this module exists to shrink, not a risk it claims to eliminate.

WHERE TO CALL IT: at the point free text is about to be embedded in a
prompt or sent as a user message to gateway.complete() -- NOT when text is
first stored in the database. What's kept in Postgres is this project's own
data, never sent externally, and a teacher viewing their own saved note or
transcript should see what they actually typed, not a scrubbed version of
it. Redact at the gateway boundary, not at the point of entry.
"""
import re

# Kenyan TSC numbers and NEMIS/admission-number-shaped strings: a run of 5+
# digits, optionally with a short alpha prefix (e.g. "TSC123456", "123456").
# Deliberately permissive on digit-run length -- under-matching a real
# number is worse here than over-matching an unrelated one, and a bare 5+
# digit run in this project's free text (a lesson-plan query, an evidence
# note, a roleplay transcript line) isn't otherwise expected to carry
# anything the model needs verbatim.
_ID_NUMBER_RE = re.compile(r"\b[A-Za-z]{0,4}\d{5,}\b")

# A capitalized word, checked individually (see _maybe_redact) against
# whether its OWN occurrence sits at a sentence boundary -- sentence-initial
# capitalization is just English grammar, not a name, but only for that one
# occurrence; the same word appearing mid-sentence elsewhere in the same
# text is still checked on its own merits.
_CAPITALIZED_WORD_RE = re.compile(r"\b[A-Z][a-zA-Z'-]{1,}\b")
_SENTENCE_START_PRECEDING_RE = re.compile(r"(?:^|[.!?]\s+|\n\s*)$")

# Capitalized by convention in this project's own domain vocabulary, not
# names -- never redacted regardless of position.
_SAFE_CAPITALIZED_TERMS = {
    "CBC", "JSS", "TSC", "TTC", "KICD", "KNEC", "DTE", "CORT", "CCE", "TPAD", "PLC", "MOE",
    "English", "Kiswahili", "Mathematics", "Science", "Standard", "Grade", "Term", "Strand",
    "T1", "T2", "T3", "I",
}


def redact(text: str | None) -> str:
    """Best-effort scrub of a piece of free text before it is sent to the
    model gateway. See module docstring for exactly what this does and
    doesn't catch."""
    if not text:
        return text or ""

    # Capitalized-word pass runs FIRST, against the text as typed, before any
    # placeholder has been inserted -- otherwise the placeholder's own
    # capital letters (e.g. "REDACTED-ID") get caught and double-wrapped by
    # this same pass. The ID-number pass runs last and only ever touches
    # digit runs, so it can't re-trigger this one either way.
    def _maybe_redact(m: re.Match) -> str:
        word = m.group(0)
        if word in _SAFE_CAPITALIZED_TERMS:
            return word
        if _SENTENCE_START_PRECEDING_RE.search(text[:m.start()]):
            return word
        return "[REDACTED-NAME]"

    text = _CAPITALIZED_WORD_RE.sub(_maybe_redact, text)
    text = _ID_NUMBER_RE.sub("[REDACTED-ID]", text)
    return text


def redact_known(text: str | None, *known_identifiers: str | None) -> str:
    """Strips specific identifiers the caller already has on hand (a
    teacher's own full_name, tsc_no, etc.) by exact, case-insensitive match,
    then runs the general redact() pass on top. Use this whenever the caller
    actually knows a real name/id that might appear in the text -- it's a
    stronger, zero-guesswork removal for exactly those values, on top of
    the generic pass for everything else."""
    if not text:
        return text or ""
    # Generic pass runs FIRST, same reason as in redact() itself: the known-
    # identifier substitution below inserts "[REDACTED]" placeholders whose
    # own capital letters would otherwise get caught and double-wrapped by
    # a generic pass run afterward.
    text = redact(text)
    for identifier in known_identifiers:
        if not identifier:
            continue
        text = re.sub(re.escape(identifier), "[REDACTED]", text, flags=re.IGNORECASE)
    return text


if __name__ == "__main__":
    _examples = [
        "James pushed Peter during break and I had to separate them.",
        "My TSC number is 123456 and I teach at Kerugoya Boys.",
        "Kevin keeps copying his neighbour's homework in English class.",
        "The CBC Grade 7 Mathematics strand went well this term.",
    ]
    for _example in _examples:
        print(f"IN : {_example}")
        print(f"OUT: {redact(_example)}")
        print()
