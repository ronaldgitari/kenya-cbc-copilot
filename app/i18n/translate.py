"""Kiswahili translation helper -- used ONLY as a display-layer step on top
of content that has ALREADY been generated (and, where relevant, grounded) in
English. Never a substitute for grounding: every caller still generates and
checks citations against the English original first, and only translates the
text that already passed.

WHY THIS IS A SEPARATE STEP RATHER THAN ASKING THE MODEL TO ANSWER IN
KISWAHILI DIRECTLY, for grounded content (TIMEC answers, lesson/SBA drafts,
mentor remarks): a citation code (e.g. CORT26-R20) is checked by exact string
match against the real corpus (see grounding_gate.check_grounding /
governance_grounding_gate.check_grounding). That check only confirms the
*code* is real -- it cannot tell whether the prose around it still says what
the excerpt actually says. If the model composed its reasoning in Kiswahili
from the start, there's more room for it to drift from the rule's actual
meaning while translating on the fly, with nothing left to catch that drift.
So: generate and ground in English first, unchanged, then translate the
already-verified text. A pure-translation prompt is a much narrower task than
"reason about a legal rule and explain it", so there's far less surface for
this step itself to introduce an error -- and the one thing it's told never
to touch is the citation codes themselves.

For UNGROUNDED content (classroom-simulator roleplay/feedback, TPAD
micro-coaching), callers don't use this -- they ask the model to respond in
Kiswahili directly (a plain instruction appended to the system prompt), since
there's no citation/fact-checking step to protect there; see each module's
own docstring.
"""
from app.gateway.model_gateway import ModelGateway

_TRANSLATE_SYSTEM_PROMPT = """You translate English text into natural, fluent Kiswahili (Swahili), for a \
Kenyan teacher audience.

Rules, strictly:
1. Translate ONLY -- do not add, remove, summarize, or explain anything beyond what the English says.
2. Any citation code in the text (a short code such as CORT26-R20, CCE-R12, or a curriculum/SBA code) must \
appear in the Kiswahili translation EXACTLY as given, unchanged, in the same place relative to the sentence \
it's part of. Never translate, reformat, or drop a code.
3. Keep the same paragraph structure as the original.
4. Output ONLY the translation -- no preamble, no notes, no repeating the English.
"""


def translate_to_kiswahili(gateway: ModelGateway, text: str) -> str:
    """Translates already-generated (and, where applicable, already-grounded)
    English text to Kiswahili for display. Returns `text` unchanged if it's
    empty or blank, rather than making a pointless model call -- callers pass
    through error/warning strings (e.g. "no governance content found") this
    way too, which is fine since those are UI copy translated separately via
    app/i18n/strings.py, not model output."""
    if not text or not text.strip():
        return text
    response = gateway.complete(_TRANSLATE_SYSTEM_PROMPT, text)
    return response.text.strip()


# Appended directly to an ungrounded system prompt (roleplay, Socratic
# feedback, TPAD micro-coaching) to make the model respond in Kiswahili from
# the start -- see module docstring for why this is safe only where there's
# no citation to protect.
KISWAHILI_RESPONSE_INSTRUCTION = (
    "\n\nRespond entirely in natural, fluent Kiswahili (Swahili), in language a Kenyan teacher would read "
    "comfortably."
)
