"""The "Document Intake" tab's backend: classify an uploaded document, hold
it in `document_intake` for human confirmation, then -- once confirmed --
trigger the real, already-existing ingestion script for it.

THIS MODULE NEVER WRITES TO curriculum_hierarchy / regulatory_* / sba_*
DIRECTLY. Its only two jobs are (1) propose a classification + metadata for
a human to confirm or correct, and (2) once confirmed, shell out to the
real per-family script (load_to_db.py / load_sba_to_db.py) exactly the way
a person running it from the terminal would -- same arguments, same
idempotency guarantees, nothing new invented here.

WHY GOVERNANCE DOCUMENTS ALWAYS GO TO MANUAL REVIEW: unlike curriculum and
SBA documents, there is no single generic "upload any legal instrument PDF"
script -- each one needs its citation scheme (how Parts/Regulations/
Schedules are numbered) verified against the real page layout first, the
same way the CUE Universities Regulations needed that done by hand before
anything could be ingested safely (2026-12-10). So a document the agent
classifies as `governance` is ALWAYS routed to the review queue with
flag_reason='new_legal_instrument', regardless of how confident the model
sounds -- confidence about *recognizing* a legal document is not the same
thing as confidence about *how it's structured*, and only the latter is
safe to automate. Extending this to auto-ingest future instruments of an
already-verified family (e.g. a future CUE amendment, once the CUE parser
exists) is a deliberate later step, not something this module guesses at.

OCR DETECTION: a document whose first several pages extract to near-zero
text is assumed to be a scan with no real text layer (confirmed true for
the 2014 Universities Regulations, 2026-12-10 -- looked clean to the eye,
extracted to 0 characters via pdfplumber, pdftotext, AND PyMuPDF). This
check runs BEFORE the model is asked to classify anything, since there's
nothing for the model to read either way.
"""
import json
import re
import uuid
from pathlib import Path
from typing import Optional

import pdfplumber

from app.gateway.model_gateway import ModelGateway

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HOLDING_DIR = REPO_ROOT / "uploads_pending"

# Below this many extracted characters across the sampled pages, treat the
# document as having no real text layer -- see module docstring.
_OCR_CHAR_THRESHOLD = 200
_SAMPLE_PAGES = 6

_CLASSIFY_SYSTEM_PROMPT = """You help route a newly uploaded PDF to the right ingestion pipeline for a \
Kenyan teacher-training app. You will be given a short human description of the \
document and a text sample taken from its first few pages. Decide which ONE of \
these families it belongs to:

- "curriculum": a KICD Competency-Based Curriculum design document for one \
  learning area and grade (has strands, sub-strands, specific learning \
  outcomes, suggested learning activities).
- "sba": a KNEC/KICD School-Based Assessment SCORING GUIDE for one learning \
  area and grade (rubrics, criteria, mark bands).
- "governance": any legal/regulatory instrument -- an Act, Regulations, a \
  Code of Conduct, a Gazette Notice, Standards or Guidelines issued by a \
  statutory body (has Parts, numbered Regulations/Sections, Schedules).
- "unrecognized": none of the above, or you cannot tell from the sample.

Respond with ONLY a JSON object, no other text, no markdown fences:
{
  "family": "curriculum" | "sba" | "governance" | "unrecognized",
  "confidence": "high" | "medium" | "low",
  "metadata": { ... },
  "reasoning": "one sentence"
}

If family is "curriculum" or "sba", metadata MUST be exactly
{"learning_area": "<plain subject name>", "grade": "<grade as it appears, e.g. 7, 8, 9>"}.
If family is "governance", metadata MUST be exactly
{"instrument_title": "<the instrument's full title>", "suggested_code_prefix": "<a short, \
all-caps citation prefix you'd propose for it, e.g. CUE>"}.
If family is "unrecognized", metadata MUST be {}.
"""


def _extract_text_sample(pdf_path: Path, max_pages: int = _SAMPLE_PAGES) -> tuple[str, bool]:
    """Returns (sample_text, looks_like_scan). looks_like_scan is True when
    the sampled pages extract to under _OCR_CHAR_THRESHOLD characters total --
    see module docstring for why this check happens before classification."""
    chunks: list[str] = []
    total_chars = 0
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages[:max_pages]:
            text = page.extract_text() or ""
            total_chars += len(text)
            if text.strip():
                chunks.append(text)
    sample = "\n\n".join(chunks)[:6000]  # keep the prompt small; a few pages is plenty to classify
    return sample, total_chars < _OCR_CHAR_THRESHOLD


def _parse_classification(raw_text: str) -> dict:
    """Defensive JSON parse -- strips a markdown fence if the model added
    one despite the instruction not to, and falls back to `unrecognized`
    with the raw text preserved as reasoning if parsing fails outright."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned)
        if parsed.get("family") not in ("curriculum", "sba", "governance", "unrecognized"):
            raise ValueError(f"unexpected family: {parsed.get('family')!r}")
        return parsed
    except (json.JSONDecodeError, ValueError, AttributeError):
        return {
            "family": "unrecognized",
            "confidence": "low",
            "metadata": {},
            "reasoning": f"Could not parse the model's classification response: {raw_text[:300]!r}",
        }


def save_upload(uploaded_bytes: bytes, original_filename: str) -> Path:
    """Saves an uploaded file into the holding folder under a unique name,
    never touching documents/ -- a row only leaves the holding folder's
    orbit once a human has confirmed what to do with it."""
    HOLDING_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}_{Path(original_filename).name}"
    dest = HOLDING_DIR / safe_name
    dest.write_bytes(uploaded_bytes)
    return dest


def classify_document(gateway: ModelGateway, stored_path: Path, description: str) -> dict:
    """Runs the OCR check and, if the document has real text, asks the
    model to classify it. Always returns a dict with keys: family,
    confidence, metadata, reasoning, flag_reason (None when the agent is
    confident and the family is auto-ingestable today)."""
    sample, looks_like_scan = _extract_text_sample(stored_path)

    if looks_like_scan:
        return {
            "family": "unrecognized",
            "confidence": "low",
            "metadata": {},
            "reasoning": (
                "The first few pages extracted to almost no text -- this looks like a scanned "
                "image with no real text layer, the same situation the 2014 Universities "
                "Regulations were in. It needs OCR or hand-transcription before anything can "
                "be parsed from it."
            ),
            "flag_reason": "ocr_needed",
        }

    result = gateway.complete(
        system_prompt=_CLASSIFY_SYSTEM_PROMPT,
        user_prompt=f"Description given by the uploader: {description}\n\n"
                    f"Text sample from the document:\n{sample}",
    )
    parsed = _parse_classification(result.text)

    family = parsed.get("family", "unrecognized")
    confidence = parsed.get("confidence", "low")

    if family == "unrecognized":
        flag_reason = "unrecognized"
    elif family == "governance":
        # Always manual review -- see module docstring on why recognizing a
        # legal document is not the same as knowing how to cite it safely.
        flag_reason = "new_legal_instrument"
    elif confidence == "low":
        flag_reason = "low_confidence"
    else:
        flag_reason = None

    parsed["flag_reason"] = flag_reason
    return parsed


# ---------------------------------------------------------------------------
# document_intake row helpers
# ---------------------------------------------------------------------------

def create_intake_record(cur, *, original_filename: str, stored_path: Path, description: str,
                          classification: dict) -> str:
    status = "ready" if classification["flag_reason"] is None else "pending_review"
    cur.execute(
        """
        INSERT INTO document_intake
            (original_filename, stored_path, description, status,
             detected_family, detected_metadata, agent_confidence, agent_reasoning, flag_reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            original_filename, str(stored_path), description, status,
            classification["family"] if classification["family"] != "unrecognized" else None,
            json.dumps(classification.get("metadata", {})),
            classification.get("confidence"),
            classification.get("reasoning"),
            classification["flag_reason"],
        ),
    )
    return cur.fetchone()[0]


def list_intake(cur, *, statuses: list[str]) -> list[dict]:
    cur.execute(
        """
        SELECT id, original_filename, stored_path, description, uploaded_at, status,
               detected_family, detected_metadata, agent_confidence, agent_reasoning,
               flag_reason, reviewer_note, ingestion_result, ingested_at
        FROM document_intake
        WHERE status = ANY(%s)
        ORDER BY uploaded_at DESC
        """,
        (statuses,),
    )
    cols = [d.name for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def set_status(cur, intake_id: str, status: str, *, reviewer_note: Optional[str] = None) -> None:
    cur.execute(
        """
        UPDATE document_intake
        SET status = %s, reviewed_at = now(), reviewer_note = COALESCE(%s, reviewer_note)
        WHERE id = %s
        """,
        (status, reviewer_note, intake_id),
    )


def update_metadata(cur, intake_id: str, metadata: dict) -> None:
    cur.execute(
        "UPDATE document_intake SET detected_metadata = %s WHERE id = %s",
        (json.dumps(metadata), intake_id),
    )


def mark_ingested(cur, intake_id: str, result: dict) -> None:
    cur.execute(
        """
        UPDATE document_intake
        SET status = 'ingested', ingestion_result = %s, ingested_at = now()
        WHERE id = %s
        """,
        (json.dumps(result), intake_id),
    )


# ---------------------------------------------------------------------------
# Running the real, existing script for a confirmed 'ready' record
# ---------------------------------------------------------------------------

def stream_known_ingestion(record: dict, result: dict):
    """Generator version of the old run_known_ingestion: shells out to the
    real per-family script (same arguments a person would type by hand),
    but yields each line of its output AS IT RUNS instead of waiting for
    it to finish and handing back one block of text. The UI uses this to
    show a live progress window (st.status) rather than a plain spinner
    with no visibility -- ingestion can take a few minutes (embedding
    generation isn't instant), and until now there was no way to tell it
    was actually making progress versus hanging.

    `result` is a plain dict the caller provides; this function sets
    result["returncode"] once the process exits (after the last line is
    yielded) -- a generator can't cleanly "return" a value to a `for`
    loop, so the caller reads it from here once the loop ends."""
    import subprocess

    family = record["detected_family"]
    metadata = record["detected_metadata"]
    if isinstance(metadata, str):
        metadata = json.loads(metadata)
    path = record["stored_path"]

    if family == "curriculum":
        module = "app.ingestion.load_to_db"
        args = [path, metadata["learning_area"], str(metadata["grade"])]
    elif family == "sba":
        module = "app.ingestion.load_sba_to_db"
        args = [path, metadata["learning_area"], str(metadata["grade"])]
    else:
        result["returncode"] = 1
        yield f"No automated ingestion script for family {family!r}."
        return

    proc = subprocess.Popen(
        # "-u": forces the CHILD process's stdout to be unbuffered. Without it, Python
        # fully block-buffers stdout whenever it isn't a real terminal (exactly the case
        # here, piped from Streamlit) -- so every print() in load_to_db.py/load_sba_to_db.py
        # would sit in the child's own buffer and arrive in one lump right as it exits,
        # instead of trickling in as it actually runs. bufsize=1 below only affects how
        # WE read the pipe; it does nothing about how the child writes to it.
        ["python3", "-u", "-m", module, *args],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,  # merge so the live window shows one in-order stream
        text=True,
        bufsize=1,  # line-buffered, so each print() in the script shows up promptly
    )
    for line in proc.stdout:
        yield line.rstrip("\n")
    proc.wait(timeout=900)  # embedding generation can be slow on modest hardware
    result["returncode"] = proc.returncode
