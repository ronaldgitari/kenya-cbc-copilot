"""Teacher-facing Streamlit UI for the CBC Lesson & SBA Co-Pilot.

A teacher can search the ingested curriculum (by code, by keyword, or
semantically), draft a grounded lesson-plan section from it, and save the
result. "Draft a section" calls the Author stage's model-gateway step
(authoring_copilot.draft_section) and runs every draft through
grounding_gate.py before it can be shown or saved -- a draft that fails
grounding is shown as failed, never silently cleaned up.

The model gateway's billing issue (previously blocking this tab) was
resolved 2026-12-03; generation was confirmed working against the real
database and gateway on 2026-12-04.

"Ask about TIMEC rules" (added 2026-12-04) is Module 1's governance
co-pilot, surfaced here rather than as a separate app -- same reasoning as
every other tab: one app a teacher already has open, one set of UI
conventions (spinner -> success/error on .grounded -> citation expander)
rather than a second thing to learn. It calls
governance_copilot.answer_question(), which carries its own extra
citation flags (SUPERSEDED, PARTIAL AMENDMENT) on top of the plain
verified/fabricated check the curriculum tabs use -- see that module's
docstring for why. `allow_superseded` defaults off and is deliberately
tucked behind "Advanced": letting a teacher casually toggle "show me
outdated law too" risks them walking away with wrong current-law
information, which is the one failure mode this whole module exists to
prevent.

"TPAD Self-Assessment" (added 2026-12-04) is Module 3 -- a teacher rates
themselves against the 5 TPAD Teaching Standards (app.retrieval.tpad_retriever
/ app.authoring.tpad_coach), gets rule-based gap/trend flags plus optional
model-generated micro-coaching for anything flagged "low", and can export an
evidence portfolio (PDF/Word) to print or manually upload to TSC's TPAD
portal -- there's no live portal integration (confirmed closed, no public
API, 2026-12-04). This tab has no grounding gate: nothing here is a
regulatory citation to verify, it's the teacher's own self-assessment data
plus generic coaching advice (see tpad_coach.py's docstring for that
distinction). The subtotal/aggregate/annual score columns from the paper
form are deliberately NOT shown here -- see migration 006's own note on why
that formula isn't implemented.

"Training Simulator" (renamed 2026-12-14, formerly "Classroom Simulator")
and "Practicum Logbook" (added 2026-12-04) are Module 4. The tab now holds
TWO structurally different modes, chosen via a "Scenario" dropdown:

  1. "Classroom simulator" -- the original freeform roleplay mode, unchanged.
     There is no corpus or rubric to ground anything against here (the user
     confirmed, 2026-12-04, there's no fixed practicum assessment rubric or
     scenario bank to build from), so the simulator
     (app.authoring.classroom_simulator) runs the model strictly as an
     in-character roleplay partner during the scenario, then gives Socratic
     (question-based, never graded) feedback once a session ends -- never
     presented as an official TSC/TTC/DTE assessment. The starter scenarios
     offered are Claude-written illustrative prompts (simulation_scenarios.
     is_illustrative), not a sourced official document.
  2. "Assigned scenario" (added 2026-12-14) -- a trainer-authored,
     knowledge-base-grounded assessment (app.authoring.training_simulator,
     migration 018), pushed to specific trainees ahead of a training event.
     Unlike mode 1, EVERY question the AI poses and EVERY piece of feedback
     it gives here IS grounded against the real governance/regulatory
     corpus, scoped to whichever instrument(s) the trainer picked when
     authoring the scenario -- see that module's own docstring. Authored and
     pushed from the separate "Create Training Scenario" tab (secondary nav,
     trainer-facing).

The logbook (app.storage.practicum_store) is the async review container the
project handoff describes: a trainee's entries (lesson-plan links, saved
simulation transcripts, or general notes) with a threaded comment log a
mentor reviews remotely and marks reviewed/needs-revision -- again no grading
rubric behind that status, just a review-workflow state. (Only mode 1's
transcripts save to the logbook for now -- an assigned-scenario attempt does
not, out of scope for the 2026-12-14 request that added it.)

Run with:  streamlit run app/ui/streamlit_app.py
"""
import json
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import streamlit as st

from app.authoring.authoring_copilot import draft_section
from app.authoring.classroom_simulator import (
    continue_session,
    end_session,
    get_session,
    list_scenarios,
    start_session,
)
from app.authoring.governance_copilot import answer_question
from app.authoring.tpad_coach import (
    detect_declining_trend,
    find_incomplete_ratings,
    flag_gaps,
    generate_micro_coaching,
)
from app.authoring.training_simulator import (
    assign_scenario,
    create_scenario,
    get_assignment_transcript,
    get_or_generate_summary,
    get_or_start_question,
    list_assigned_scenarios,
    list_assignments_for_scenario,
    list_scenarios_by_trainer,
    list_trainees,
    submit_answer,
)
from app.config import load_config
from app.evaluation.telemetry import (
    get_reported_blockers,
    record_context_signal,
    record_input_signal,
    record_process_signal,
    record_product_signal,
)
from app.export.tpad_portfolio_export import export_portfolio_docx, export_portfolio_pdf
from app.gateway.model_gateway import ModelGateway
from app.grounding.grounding_gate import check_grounding, format_report
from app.i18n.strings import SW_STRINGS
from app.ingestion.intake_agent import (
    classify_document,
    create_intake_record,
    list_intake,
    mark_ingested,
    save_upload,
    set_status,
    stream_known_ingestion,
    update_metadata,
)
from app.retrieval.curriculum_retriever import (
    get_node_by_code,
    search_nodes_by_title,
    search_passages,
)
from app.retrieval.governance_retriever import get_provision_by_code, get_schedule_by_code, list_instruments
from app.retrieval.tpad_retriever import (
    add_evidence_note,
    get_or_create_appraisal_period,
    get_ratings,
    get_standards_with_indicators,
    upsert_learner_progress,
    upsert_rating,
)
from app.storage.plan_store import get_or_create_teacher, save_lesson_plan
from app.ui import ui_shell
from app.storage.practicum_store import (
    add_comment,
    assign_mentor,
    create_logbook_entry,
    get_comments,
    get_entries_for_mentor,
    get_entries_for_trainee,
    get_unassigned_entries,
    set_entry_status,
)

# Baptista branding (2026-12-05): the product was renamed from "CBC Lesson &
# SBA Co-Pilot" / "Digital TIMEC & TPAD Companion" to "Baptista". This is a
# cosmetic rename only -- page title, tab icon, sidebar wordmark, and a small
# font/polish CSS pass. No tab, route, or behaviour below changes.
_ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"
_FAVICON_PATH = _ASSETS_DIR / "favicon.png"
# Browser-tab favicon only -- still the old raster mark (favicon.png), since
# that needs a rasterized image file, not inline SVG. Not part of the
# 2026-12-14 leaf-SVG swap below; ask if you want this rasterized from the
# new leaf too.

# Line-art leaf mark (2026-12-14, replaces the old feather_mark.png raster
# icon everywhere it appeared -- sidebar brand row and Home hero). Inlined as
# raw SVG, not an <img>, so its stroke color is one hex value in the markup
# itself rather than a second baked-in image asset to keep in sync with the
# theme's accent color.
_BAPTISTA_LEAF_SVG_TEMPLATE = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36" class="{css_class}" fill="none" aria-hidden="true">
  <path
    d="M29.5 6.5C29.5 6.5 29.8 19.2 23.4 25.6C17.8 31.2 9.4 30.6 6.8 28.0C4.2 25.4 3.6 17.0 9.2 11.4C15.6 5.0 29.5 6.5 29.5 6.5Z"
    stroke="{color}"
    stroke-width="2.2"
    stroke-linejoin="round"
  />
  <path
    d="M7.5 28.5L26.5 9.5"
    stroke="{color}"
    stroke-width="2.1"
    stroke-linecap="round"
  />
  <path
    d="M13.5 22.5L13.0 16.5"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
  <path
    d="M17.5 18.5L17.0 12.5"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
  <path
    d="M21.5 14.5L21.0 10.0"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
  <path
    d="M13.5 22.5L19.5 23.0"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
  <path
    d="M17.5 18.5L23.5 19.0"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
  <path
    d="M21.5 14.5L26.0 15.0"
    stroke="{color}"
    stroke-width="1.8"
    stroke-linecap="round"
  />
</svg>
""".strip()


def _leaf_svg(size: str, color: str = "#D95338") -> str:
    """Returns the leaf mark sized via the existing .brand-icon--{size} CSS
    class (height set there, width:auto -- same sizing contract the old
    <img> used) rather than literal width/height attributes, so it drops
    into _brand_row() below unchanged."""
    return _BAPTISTA_LEAF_SVG_TEMPLATE.format(css_class=f"brand-icon--{size}", color=color)

st.set_page_config(
    page_title="Baptista",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else "🪶",
    layout="wide",
)

# Font + light visual polish only -- every selector here is additive (new
# font-family, radius, border), nothing here removes or overrides Streamlit's
# own functional styling, so a selector that no longer matches a future
# Streamlit release just has no effect rather than breaking anything.
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700&display=swap');

    html, body, [class^="st-"], [class*=" st-"], .stApp,
    .stButton > button, .stDownloadButton > button,
    input, textarea, select {
        font-family: 'Plus Jakarta Sans', 'Source Sans Pro', Arial, sans-serif !important;
    }
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Plus Jakarta Sans', 'Source Sans Pro', Arial, sans-serif !important;
        font-weight: 700 !important;
    }
    .stButton > button, .stDownloadButton > button {
        border-radius: 8px !important;
    }
    section[data-testid="stSidebar"] {
        /* neutral, theme-agnostic divider -- a hardcoded hex here would look
           wrong in whichever of light/dark mode it wasn't tuned for */
        border-right: 1px solid rgba(128, 128, 128, 0.25);
    }
    /* Streamlit's own icon glyphs (sidebar collapse arrow, button icons, etc.)
       are rendered via a ligature icon font -- forcing our font onto them
       would print the literal ligature name instead of the glyph, so they
       are explicitly exempted from the font override above. */
    [data-testid="stIconMaterial"] {
        font-family: "Material Symbols Rounded", "Material Icons" !important;
    }
    div[data-testid="stExpander"], div[data-testid="stContainer"] {
        border-radius: 10px !important;
    }
    /* Brand icon+name lockup -- used in the sidebar (small) and on the Home
       hero (large). Gap is the literal ~1.05mm / "two spaces" asked for;
       CSS mm is a physical unit the browser resolves itself, so this holds
       regardless of screen DPI. */
    .brand-row {
        display: flex;
        align-items: center;
        gap: 1.05mm;
    }
    /* Pulls the sidebar lockup up onto the same line as Streamlit's own
       "<<" collapse control (in stSidebarHeader, just above): negative
       margin lifts this row into that header band, and -- since it's a
       margin, not absolute positioning -- every element after it (the nav
       buttons) shifts up with it, so no gap is left behind. Left position
       is untouched; this only moves it vertically.
       width: fit-content keeps this div's own hit-box to just the icon+text
       -- .brand-row is a block-level flex container, which otherwise
       stretches to the sidebar's full width by default; that invisible
       stretch was sitting on top of (and swallowing clicks on) the "<<"
       button, since this row renders later in the stacking order. */
    .brand-row--sidebar { margin-top: -68px; margin-bottom: 4px; width: fit-content; }
    .brand-icon--sidebar { height: 1.6rem; width: auto; display: block; }
    .brand-text--sidebar { font-size: 1.3rem; font-weight: 700; line-height: 1; white-space: nowrap; }
    .brand-icon--home { height: 5rem; width: auto; display: block; }
    .brand-text--home {
        font-size: 5rem;
        font-weight: 700;
        line-height: 1;
        white-space: nowrap;
        letter-spacing: -0.02em;
    }
    /* Home hero -- centered both ways within the content pane, as its own
       section rather than text pinned to the top-left. */
    .home-hero {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        min-height: 60vh;
    }
    .home-hero .brand-row--home { justify-content: center; }
    .brand-desc--home {
        font-size: 1rem !important;
        line-height: 1.5 !important;
        /* 2.1x the original 8mm gap. !important because Streamlit's own
           "p, ol, ul, dl { margin-top: 0 }" reset (scoped to an
           st-emotion-cache class on the markdown wrapper) is MORE specific
           than a single ".brand-desc--home" class selector and was
           silently winning, flattening this margin to 0 regardless of
           the value set here. */
        margin-top: 16.8mm !important;
        max-width: 54ch;
        opacity: 0.72;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# "Warm Editorial Workspace" redesign trial (2026-12-14) -- additive theme
# CSS on top of the font/brand block above. See assets/baptista.css's own
# header comment; not yet committed to main.
_BAPTISTA_CSS_PATH = _ASSETS_DIR / "baptista.css"
if _BAPTISTA_CSS_PATH.exists():
    st.markdown(f"<style>{_BAPTISTA_CSS_PATH.read_text()}</style>", unsafe_allow_html=True)


@st.cache_resource
def _get_connection():
    import psycopg
    config = load_config()
    return psycopg.connect(config.db.dsn, autocommit=True)


def _cursor():
    return _get_connection().cursor()


@st.cache_resource
def _get_gateway():
    config = load_config()
    return ModelGateway(config.gateway)


def _friendly_gateway_error(exc: Exception) -> None:
    """Shown instead of letting a model-gateway failure (timeout, rate limit,
    network blip, DB hiccup) crash the whole Streamlit run with a raw
    traceback. Only the exception's TYPE is shown, never str(exc) -- an API
    client's error text can carry request/auth details, and this project has
    already had one API key exposed and rotated after being pasted somewhere
    it shouldn't have been. Whoever runs the service checks its own logs for
    the full detail; nothing sensitive goes to the browser."""
    st.error(
        f"Something went wrong talking to the model service or database ({type(exc).__name__}). "
        "This is usually transient (a timeout, a rate limit, a brief network blip) -- try again "
        "in a moment. If it keeps happening, check the service's own logs on the server."
    )


def _record_input_signal_if_first_entry(cur, trainee_id: str) -> None:
    """Holton/CIPP Input signal: a snapshot of a trainee's TPAD readiness,
    taken once -- the moment their FIRST practicum logbook entry is
    created (checked by looking at their entries BEFORE this call site
    creates the new one). Wrapped so a telemetry hiccup never blocks or
    undoes the entry save itself, same reasoning as the Context signal's
    own wrapping below."""
    try:
        if not get_entries_for_trainee(cur, trainee_id, limit=1):
            record_input_signal(cur, trainee_id)
    except Exception as exc:
        st.warning(
            f"Entry saved, but the evaluation signal wasn't recorded ({type(exc).__name__}). "
            "Not a problem for the entry itself."
        )


def _format_timestamp(ts) -> str:
    """Natural, concise display for a submitted_at/reviewed_at value --
    psycopg returns a real datetime for a TIMESTAMPTZ column, so this just
    formats it (e.g. "4 Dec 2026, 2:53 PM") instead of the long default
    str(datetime) repr (e.g. "2026-12-04 14:53:07.123456+03:00")."""
    if ts is None:
        return ""
    try:
        return ts.strftime("%-d %b %Y, %-I:%M %p")
    except (AttributeError, ValueError):
        return str(ts)


_UNASSIGNED_OVERDUE_DAYS = 4


def _is_overdue(submitted_at, days: int = _UNASSIGNED_OVERDUE_DAYS) -> bool:
    """True once a still-unassigned submission has been sitting for more
    than `days` days. submitted_at is a tz-aware TIMESTAMPTZ value from
    psycopg; compares against "now" in the same (UTC) timezone rather than
    a naive datetime.now(), which would raise on the subtraction."""
    if submitted_at is None:
        return False
    try:
        return (datetime.now(timezone.utc) - submitted_at).days >= days
    except TypeError:
        return False


def _render_citation_clauses(codes: list[str]) -> None:
    """Renders one expander per cited governance code, each showing the
    clause's full verbatim text -- the functional equivalent of a hyperlink
    to the source clause (there's no public URL for an individual CORT/CCE
    regulation to link to). Always looked up FRESH from the database rather
    than any copy saved at generation time, so if the corpus is ever
    corrected or a provision is later superseded, this always reflects the
    current real row -- same exact-match discipline as the grounding gate
    itself (get_provision_by_code/get_schedule_by_code), never a cached or
    re-typed copy of the text."""
    for code in codes:
        with _cursor() as cur:
            is_schedule = "-SCH" in code
            node = get_schedule_by_code(cur, code) if is_schedule else get_provision_by_code(cur, code)
        if node is None:
            st.caption(
                _t("citation.could_not_look_up",
                   "⚠️ `{code}` -- could not be looked up (may have been removed from the corpus).")
                .format(code=code)
            )
            continue
        flags = []
        if node.get("status") == "superseded":
            flags.append(
                _t("citation.superseded_replaced_by", "SUPERSEDED, replaced by {code}")
                .format(code=node["replacement_citation_code"])
                if node.get("replacement_citation_code") else _t("citation.superseded", "SUPERSEDED")
            )
        if node.get("is_partial_amendment"):
            flags.append(_t("citation.partial_amendment",
                             "PARTIAL AMENDMENT -- not the full text of the regulation it touches"))
        flag_str = f"  ⚠️ {', '.join(flags)}" if flags else ""
        title = node.get("margin_title") or (f"{node.get('schedule_ordinal', '')} Schedule" if is_schedule else "")
        with st.expander(f"📖 {code} -- {title}{flag_str}"):
            # Exact "address" within the source document: the instrument's own full title (added
            # 2026-12-14 -- see get_provision_by_code/get_schedule_by_code's own note), the Part/Chapter
            # it falls under (regulations only -- schedules aren't grouped under a Part), and the
            # regulation/schedule locator itself. source_page is never populated anywhere in the
            # governance ingestion pipeline (confirmed -- it's nullable and no loader sets it, not for
            # CORT/CCE, nor for the PDF-extracted UGR_2026/UGR_2014), so it's shown only on the rare
            # chance it's ever backfilled, never faked. There is no line-level location tracked anywhere
            # in this corpus at all -- not shown, rather than invented.
            doc_name = node.get("instrument_full_title") or node.get("source_document", "")
            locator_bits = [doc_name]
            if not is_schedule and node.get("part_title"):
                locator_bits.append(f"Part {node.get('part_number', '')}: {node['part_title']}".strip(": "))
            if not is_schedule and node.get("regulation_number"):
                locator_bits.append(f"Reg {node['regulation_number']}")
            if is_schedule and node.get("schedule_ordinal"):
                locator_bits.append(f"{node['schedule_ordinal']} Schedule")
            if node.get("source_page"):
                locator_bits.append(f"p.{node['source_page']}")
            st.caption(" · ".join(b for b in locator_bits if b))
            st.write(node["content_summary"] if is_schedule else node["full_text"])


def _render_assignment_review(assignment_id: str) -> None:
    """Shared by the trainee's "review my results" view and the trainer's
    per-trainee review (both added 2026-12-14, see training_simulator's
    module docstring) -- the full question-by-question history for one
    trainee's attempt at an assigned scenario, plus the one shared grounded
    performance summary (generated lazily on first view by EITHER party --
    see training_simulator.get_or_generate_summary -- then cached, so a
    second viewer sees the same thing rather than triggering a fresh
    generation)."""
    with _cursor() as cur:
        transcript = get_assignment_transcript(cur, assignment_id)

    if not transcript["responses"]:
        st.caption(_t("ts.review_not_started", "Not started yet."))
        return

    for r in transcript["responses"]:
        st.markdown(
            f"**{_t('ts.question_label', 'Question {n} of {total}').format(n=r['question_number'], total=transcript['num_questions'])}**"
        )
        st.write(r["question_text"])
        if r["trainee_answer"] is not None:
            st.caption(_t("ts.your_answer", "Your answer"))
            st.write(r["trainee_answer"])
            if r["feedback_text"]:
                st.caption(_t("ts.feedback_header", "Feedback"))
                st.write(r["feedback_text"])
                if r["feedback_citations"]:
                    _render_citation_clauses(r["feedback_citations"])
        else:
            st.caption(_t("ts.review_question_unanswered", "Not answered yet."))
        st.divider()

    if transcript["status"] == "completed":
        st.markdown(f"##### {_t('ts.summary_header', 'Performance summary & areas to improve')}")
        try:
            with _cursor() as cur:
                gw = _get_gateway()
                summary_text, summary_citations, summary_grounded = get_or_generate_summary(
                    cur, gw, assignment_id, language=st.session_state["ui_language"],
                )
        except Exception as e:
            _friendly_gateway_error(e)
        else:
            if not summary_grounded:
                st.warning(_t("ts.feedback_unverified_warning",
                    "A citation here could not be verified even after a retry -- treat this as "
                    "unverified and double-check before relying on it."
                ))
            st.write(summary_text)
            if summary_citations:
                st.caption(_t("ts.verified_citations_caption",
                              "Verified citations -- expand to read the clause word-for-word:"))
                _render_citation_clauses(summary_citations)


def _render_simulation_transcript(session_detail: dict) -> None:
    """Shared by both logbook views (trainee + mentor) for a saved
    simulation_transcript entry -- the transcript, the trainee-facing
    Socratic feedback, and the separate, grounded mentor remarks (see
    classroom_simulator.generate_mentor_remarks())."""
    for turn in session_detail["transcript"]:
        st.markdown(f"**{turn.role}:** {turn.text}")
    if session_detail["feedback_text"]:
        st.markdown(f"###### {_t('shared.reflective_feedback_trainee', 'Reflective feedback (trainee-facing)')}")
        st.info(session_detail["feedback_text"])
    if session_detail["mentor_remarks"]:
        st.markdown(f"###### {_t('shared.mentor_remarks_header', 'Mentor remarks')}")
        st.caption(_t("shared.mentor_remarks_short_caption",
            "Informal practice-review notes, not a score or an official TSC/TTC/DTE assessment. Citations, "
            "where present, are verified against the real Code of Regulations/Conduct corpus."
        ))
        st.write(session_detail["mentor_remarks"])
        if session_detail["mentor_remarks_citations"]:
            st.caption(_t("cs.mentor_remarks_citations_caption",
                          "Verified citations -- expand to read the clause word-for-word:"))
            _render_citation_clauses(session_detail["mentor_remarks_citations"])
        else:
            st.caption(_t("cs.mentor_remarks_no_citations", "No governance citations applied to this scenario."))
        if session_detail["mentor_remarks_grounded"] is False:
            st.warning(_t("shared.citation_unverified_short",
                "A citation here could not be verified even after a retry -- treat this as unverified."
            ))


# Left-hand vertical nav (Claude-UI-style), replacing the old horizontal
# st.tabs() row. Only 3 of the 8 sections are reachable from here --
# "Draft a section", "Search curriculum", "Look up a code", "Check grounding"
# and "TPAD Self-Assessment" are deliberately hidden from navigation per
# request (2026-12-04), not removed: each one's code is still below, just
# gated behind an `if selected == ...` that nothing in the sidebar can ever
# select. Re-adding a hidden section back to daily use is a one-line change
# to _NAV_ITEMS below.
#
# The collapse behaviour asked for ("a minimize icon to hide them") is
# Streamlit's own built-in sidebar chevron -- it already collapses whatever
# is placed in st.sidebar, so nothing custom is needed to get that.
#
# Nav is button-based rather than a single st.radio group so that the
# mentor/management items below can sit in their own bordered container,
# visually separated from the other three by a divider (2026-12-05 request)
# -- a single st.radio can't give a subset of its own options a different
# border. "Reported Blockers" sits as its own item directly below
# "Unassigned Submissions" in that box (2026-12-05 request, split out of
# what was briefly a sub-tab inside it); "Blocker Insights" is the
# management-facing aggregate dashboard over the same reported-blocker data.
# Labels are resolved via _t() at render time (below), not baked in here --
# this list is built once at import time, before _t() (and the language
# toggle it reads) exist yet, so each entry keeps its i18n KEY, not the
# already-resolved text; the tab-routing `tab` value is untouched either way.
_MAIN_NAV_ITEMS = [
    ("nav.training_simulator", "Training Simulator", "Training Simulator"),
    ("nav.practicum_logbook", "Practicum Logbook", "Practicum Logbook"),
    ("nav.timec_rules", "Ask about TIMEC rules", "Ask about TIMEC rules"),
    ("nav.cue_guidelines", "Ask about CUE guidelines", "Ask about CUE guidelines"),
]
_SECONDARY_NAV_ITEMS = [
    ("nav.create_training_scenario", "Create Training Scenario", "Create Training Scenario"),
    ("nav.unassigned_submissions", "Unassigned Submissions", "Unassigned Submissions"),
    # 2026-12-14 redesign: "Reported Blockers" and "Blocker Insights" merged
    # into one unified page (see that section's own note) -- one nav entry
    # replaces the previous two.
    ("nav.blockers_insights", "Blockers & Insights", "Blockers & Insights"),
    ("nav.document_intake", "Document Intake", "Document Intake"),
]

_HOME = "Home"

if "active_nav" not in st.session_state:
    st.session_state["active_nav"] = _HOME
if "ui_language" not in st.session_state:
    st.session_state["ui_language"] = "en"


def _go_to(tab: str) -> None:
    st.session_state["active_nav"] = tab
    st.rerun()


def _t(key: str, en_text: str) -> str:
    """Static-interface-text translation (see app/i18n/strings.py's own
    docstring for why this is separate from app/i18n/translate.py, which
    handles AI-generated content instead). Falls back to `en_text` when the
    language is English, or when `key` hasn't been added to SW_STRINGS yet --
    so an untranslated string never breaks the page."""
    if st.session_state.get("ui_language") == "sw":
        return SW_STRINGS.get(key, en_text)
    return en_text


def _brand_row(size: str) -> str:
    """Icon+name lockup as one HTML snippet, so the gap between them is the
    exact ~1.05mm asked for rather than whatever gap Streamlit's own layout
    would put between two separate elements. `size` is "sidebar" or "home"."""
    icon_html = _leaf_svg(size)
    return (
        f'<div class="brand-row brand-row--{size}">'
        f'{icon_html}<span class="brand-text--{size}">Baptista</span>'
        f'</div>'
    )


# Hoisted to module level (2026-12-14 redesign) so both the Home page's
# recent-activity card and the Training Simulator's assigned-scenario list
# can render the same status tag/dates HTML -- previously defined only
# locally inside the Training Simulator tab's own branch.
_TS_STATUS_COLORS = {"pending": "#6b7280", "in_progress": "#2563eb", "completed": "#16a34a"}


def _ts_status_tag_html(status: str) -> str:
    color = _TS_STATUS_COLORS.get(status, "#6b7280")
    label = {
        "pending": _t("ts.status_pending", "Pending"),
        "in_progress": _t("ts.status_in_progress", "In progress"),
        "completed": _t("ts.status_completed", "Completed"),
        "overdue": _t("ts.status_overdue", "Overdue"),
    }.get(status, status)
    return (
        f"<span style='background:{color}22; color:{color}; padding:2px 10px; "
        f"border-radius:999px; font-size:0.8em; font-weight:600; white-space:nowrap;'>"
        f"{label}</span>"
    )


def _ts_dates_line_html(a: dict) -> str:
    posted = a["created_at"].date() if a["created_at"] else ""
    if a["display_status"] == "overdue":
        overdue_tooltip = _t("ts.overdue_tooltip", "Overdue")
        due_html = (
            f"<span style='color:#dc2626; font-weight:600;' title='{overdue_tooltip}'>"
            f"{a['due_date']} ℹ️</span>"
        )
    else:
        due_html = str(a["due_date"])
    posted_label = _t("ts.posted_label", "Posted")
    due_label = _t("ts.due_label", "Due")
    return f"<small>{posted_label} {posted} &middot; {due_label}: {due_html}</small>"


with st.sidebar:
    st.markdown(_brand_row("sidebar"), unsafe_allow_html=True)

    session_user_id, session_role, session_name = ui_shell.render_session_card(_cursor, _t)

    st.divider()
    ui_shell.render_grouped_nav(
        _HOME, _MAIN_NAV_ITEMS, _SECONDARY_NAV_ITEMS, _t, st.session_state["active_nav"],
    )

selected = st.session_state["active_nav"]

if selected == _HOME:
    # "Warm Editorial Workspace" redesign trial (2026-12-14): replaces the
    # previous empty centered-hero splash with a personalized greeting, 3
    # quick-action launch cards, a recent-activity/progress card, and a
    # right-rail summary of the signed-in person's own practicum + blockers.
    # Preview only -- not yet committed to main.
    _home_description_en = (
        "Your everyday teaching companion &mdash; plan CBC lessons, practice classroom scenarios or "
        "work through training checks your trainer has set for you, and get clear answers about "
        "TIMEC and university rules. Every answer is checked against the real official documents "
        "before you see it."
    )

    if session_name:
        st.markdown(f"## {_t('home.greeting', 'Hi, {name}').format(name=session_name)}")
    else:
        st.markdown('<div class="brand-row brand-row--home" style="justify-content:flex-start;">'
                     + _brand_row("home") + '</div>', unsafe_allow_html=True)
    st.caption(_t("home.description", _home_description_en))

    st.markdown(f"##### {_t('home.quick_actions_header', 'Quick start')}")
    qa1, qa2, qa3 = st.columns(3)
    with qa1:
        with st.container(key="card_quick_practice", border=True):
            st.markdown(f"**{_t('home.action_practice_scenario', 'Practice a Scenario')}**")
            st.caption(_t("home.action_practice_scenario_sub",
                          "Roleplay a classroom situation or work through a trainer-assigned check."))
            if st.button(_t("common.open", "Open"), key="qa_sim", use_container_width=True):
                _go_to("Training Simulator")
    with qa2:
        with st.container(key="card_quick_logbook", border=True):
            st.markdown(f"**{_t('home.action_practicum_logbook', 'Open Practicum Logbook')}**")
            st.caption(_t("home.action_practicum_logbook_sub",
                          "Log and review lesson plans, transcripts, and reflections."))
            if st.button(_t("common.open", "Open"), key="qa_logbook", use_container_width=True):
                _go_to("Practicum Logbook")
    with qa3:
        with st.container(key="card_quick_rules", border=True):
            st.markdown(f"**{_t('home.action_check_rules', 'Check TIMEC & CUE Rules')}**")
            st.caption(_t("home.action_check_rules_sub",
                          "Ask a grounded question about TIMEC or university regulations."))
            if st.button(_t("common.open", "Open"), key="qa_rules", use_container_width=True):
                _go_to("Ask about TIMEC rules")

    st.write("")
    main_col, rail_col = st.columns([2, 1])

    with main_col:
        with st.container(key="card_recent_activity", border=True):
            st.markdown(f"**{_t('home.recent_activity_header', 'Recent Active Scenarios & Practice')}**")
            if not session_user_id:
                st.caption(_t("home.sign_in_prompt",
                               "Enter your name in the Session card (left) to see your progress here."))
            else:
                with _cursor() as cur:
                    home_assigned = list_assigned_scenarios(cur, session_user_id)
                if not home_assigned:
                    st.caption(_t("home.no_recent_activity", "No recent activity yet."))
                for a in home_assigned[:4]:
                    hcol1, hcol2 = st.columns([4, 1])
                    with hcol1:
                        st.markdown(f"{'✅ ' if a['status'] == 'completed' else ''}{a['title']}")
                    with hcol2:
                        st.markdown(_ts_status_tag_html(a.get("display_status", a["status"])),
                                    unsafe_allow_html=True)

    with rail_col:
        with st.container(key="card_practicum_summary", border=True):
            st.markdown(f"**{_t('home.my_practicum_summary', 'My Practicum Summary')}**")
            if not session_user_id:
                st.caption(_t("home.sign_in_prompt",
                               "Enter your name in the Session card (left) to see your progress here."))
            else:
                with _cursor() as cur:
                    home_entries = get_entries_for_trainee(cur, session_user_id, limit=5)
                if not home_entries:
                    st.caption(_t("home.no_recent_activity", "No recent activity yet."))
                for e in home_entries[:3]:
                    st.caption(f"{e['title']} — {e['status']}")

        with st.container(key="card_home_blockers", border=True):
            st.markdown(f"**{_t('home.reported_blockers_rail', 'Reported Blockers')}**")
            with _cursor() as cur:
                home_blockers = get_reported_blockers(cur, limit=3)
            if not home_blockers:
                st.caption(_t("home.no_recent_activity", "No recent activity yet."))
            for b in home_blockers:
                st.caption(f"{b['trainee_name']}: {b['text'][:80]}")

if selected == "Draft a section":
    st.subheader("Draft a grounded lesson-plan section")
    st.caption(
        "Retrieves relevant curriculum content, drafts from it, and checks every citation "
        "before showing it to you. A draft that fails grounding is shown as failed, never "
        "silently cleaned up -- and can't be saved."
    )
    gen_query = st.text_input(
        "What should this section cover?",
        placeholder='e.g. "a short activity for introducing yourself politely"',
        key="gen_query",
    )
    gcol1, gcol2, gcol3 = st.columns(3)
    with gcol1:
        gen_top_k = st.number_input("Curriculum excerpts to use", min_value=1, max_value=10, value=3, key="gen_top_k")
    with gcol2:
        gen_grade = st.text_input("Grade (optional)", placeholder="Grade 7", key="gen_grade")
    with gcol3:
        gen_area = st.text_input("Learning area (optional)", placeholder="English", key="gen_area")

    if st.button("Draft section", type="primary") and gen_query:
        with st.spinner("Retrieving curriculum content and drafting..."):
            try:
                with _cursor() as cur:
                    draft = draft_section(
                        cur, _get_gateway(), gen_query, top_k=int(gen_top_k),
                        grade_level=gen_grade or None, learning_area_name=gen_area or None,
                        language=st.session_state["ui_language"],
                    )
            except Exception as e:
                _friendly_gateway_error(e)
            else:
                st.session_state["last_draft"] = draft
                st.session_state["last_draft_query"] = gen_query

    draft = st.session_state.get("last_draft")
    if draft is not None:
        if not draft.retrieved_codes:
            st.warning("No relevant curriculum content found for this query -- nothing was drafted.")
        else:
            if draft.grounded:
                st.success(f"Grounded (passed on attempt {draft.attempts})")
            else:
                st.error(f"NOT grounded after {draft.attempts} attempt(s) -- see citations below.")
            st.write(draft.draft_text)
            st.caption(
                f"Curriculum excerpts offered: {draft.retrieved_codes} · "
                f"tokens in={draft.input_tokens} out={draft.output_tokens} · "
                f"{draft.latency_seconds:.2f}s"
            )
            with st.expander("Citation check"):
                for c in draft.grounding.citations:
                    mark = "✅" if c.verified else "❌ FABRICATED"
                    st.write(f"{mark}  `{c.code}`" + (f" — {c.node['title']}" if c.node else ""))

            if draft.grounded:
                st.divider()
                st.caption("Save this as a lesson plan draft")
                scol1, scol2 = st.columns([2, 1])
                with scol1:
                    author_name = st.text_input("Your name", key="author_name")
                with scol2:
                    plan_title = st.text_input("Title", value=st.session_state.get("last_draft_query", ""), key="plan_title")
                if st.button("Save draft"):
                    if not (author_name and plan_title):
                        st.warning("Enter your name and a title first.")
                    else:
                        try:
                            with _cursor() as cur:
                                author_id = get_or_create_teacher(cur, author_name)
                                save_result = save_lesson_plan(
                                    cur, author_id=author_id, title=plan_title,
                                    content={
                                        "draft_text": draft.draft_text,
                                        "query": st.session_state.get("last_draft_query", ""),
                                        "retrieved_codes": draft.retrieved_codes,
                                    },
                                    cited_codes=draft.grounding.verified_codes,
                                )
                        except Exception as e:
                            _friendly_gateway_error(e)
                        else:
                            st.success(
                                f"Saved as lesson plan `{save_result['lesson_plan_id']}`, "
                                f"linked to {len(save_result['linked_codes'])} curriculum code(s)."
                            )
                            if save_result["missing_codes"]:
                                st.warning(f"Could not link: {save_result['missing_codes']}")

if selected == "Search curriculum":
    st.subheader("Find relevant curriculum content")
    query = st.text_input(
        "What are you looking for?",
        placeholder='e.g. "how can learners introduce themselves and others politely"',
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        top_k = st.number_input("Results", min_value=1, max_value=20, value=5)
    with col2:
        passage_type = st.selectbox(
            "Passage type",
            ["(any)", "rationale", "suggested_activity", "assessment_guidance", "sba_rubric_text"],
        )
    with col3:
        search_mode = st.radio("Mode", ["Semantic", "Title keyword"], horizontal=True)

    if st.button("Search", type="primary") and query:
        with st.spinner("Searching..."):
            with _cursor() as cur:
                if search_mode == "Semantic":
                    pt = None if passage_type == "(any)" else passage_type
                    results = search_passages(cur, query, top_k=int(top_k), passage_type=pt)
                    if not results:
                        st.info("No results.")
                    for r in results:
                        with st.container(border=True):
                            st.markdown(
                                f"**{r['code']}** — {r['title']}  \n"
                                f"*Theme {r['theme_code']}: {r['theme_title']}* · "
                                f"{r['grade_level']} {r['learning_area_name']} · "
                                f"distance `{r['distance']:.4f}`"
                            )
                            st.caption(f"{r['passage_type']}, source page {r['source_page']}")
                            st.write(r["passage_text"])
                else:
                    results = search_nodes_by_title(cur, query, limit=int(top_k))
                    if not results:
                        st.info("No results.")
                    for n in results:
                        with st.container(border=True):
                            st.markdown(
                                f"**{n['code']}** — {n['title']}  \n"
                                f"*Theme {n['theme_code']}: {n['theme_title']}* · "
                                f"{n['grade_level']} {n['learning_area_name']}"
                            )
                            if n["key_inquiry_questions"]:
                                st.caption("Key Inquiry Questions: " + "; ".join(n["key_inquiry_questions"]))

if selected == "Look up a code":
    st.subheader("Exact-match lookup")
    st.caption("The same check a generated citation has to pass -- if it's not here, it's fabricated.")
    code = st.text_input("KICD code", placeholder="e.g. G7-ENG-1.1.1")
    if st.button("Look up") and code:
        with _cursor() as cur:
            node = get_node_by_code(cur, code.strip())
        if node is None:
            st.error(f"NOT FOUND: '{code}' does not exist in curriculum_hierarchy.")
        else:
            st.success(f"Found: {node['title']} ({node['node_type']})")
            st.json({
                "code": node["code"],
                "theme": f"{node['theme_code']} {node['theme_title']}",
                "grade_level": node["grade_level"],
                "learning_area": node["learning_area_name"],
                "key_inquiry_questions": node["key_inquiry_questions"],
                "core_competencies": node["core_competencies"],
                "core_values": node["core_values"],
                "pcis": node["pcis"],
                "source": f"{node['source_document']} p.{node['source_page']}",
            })

if selected == "Check grounding":
    st.subheader("Check a piece of text for fabricated citations")
    st.caption(
        "Paste anything that cites KICD codes (e.g. a draft lesson plan). Every "
        "code found gets checked against the real curriculum_hierarchy table."
    )
    text = st.text_area("Text to check", height=200)
    require_citation = st.checkbox("Require at least one citation", value=True)
    if st.button("Check grounding") and text:
        with _cursor() as cur:
            result = check_grounding(cur, text, require_at_least_one=require_citation)
        if result.ok:
            st.success("PASS")
        else:
            st.error("FAIL")
        st.code(format_report(result))

if selected == "Ask about TIMEC rules":
    st.subheader(_t("timec.subheader", "Ask about TIMEC rules"))
    st.caption(_t("timec.caption",
        "Ask a plain-language question about the Code of Regulations for Teachers, the Code "
        "of Conduct and Ethics, or the 2026 Amendment. Every answer is grounded in real "
        "excerpts and checked before it's shown -- an answer the corpus can't support comes "
        "back as not grounded, never a guess."
    ))
    timec_query = st.text_input(
        _t("timec.your_question", "Your question"),
        placeholder=_t("timec.your_question_placeholder",
                        'e.g. "What is my probation period if I am on contract?"'),
        key="timec_query",
    )

    with st.expander(_t("timec.advanced", "Advanced")):
        # Options are real instrument short-names used elsewhere in the
        # codebase (instrument_short_name filter) -- left untranslated, same
        # reasoning as blocker categories in strings.py's docstring: a code,
        # not prose.
        timec_instrument = st.selectbox(
            _t("timec.restrict_instrument", "Restrict to one instrument (optional)"),
            ["(any)", "CORT_2015", "CCE_2015", "CORT_AMEND_2026"],
            key="timec_instrument",
        )
        timec_allow_superseded = st.checkbox(
            _t("timec.allow_superseded",
               "Allow citing superseded law (only for a deliberately historical question, "
               "e.g. \"what did the old rule say before the 2026 amendment?\")"),
            value=False,
            key="timec_allow_superseded",
        )
        timec_top_k = st.number_input(
            _t("timec.excerpts_to_use", "Governance excerpts to use"),
            min_value=1, max_value=10, value=5, key="timec_top_k",
        )

    if st.button(_t("timec.ask", "Ask"), type="primary") and timec_query:
        with st.spinner("Checking the governance corpus..."):
            try:
                with _cursor() as cur:
                    result = answer_question(
                        cur, _get_gateway(), timec_query, top_k=int(timec_top_k),
                        instrument_short_name=None if timec_instrument == "(any)" else timec_instrument,
                        allow_superseded=timec_allow_superseded,
                        language=st.session_state["ui_language"],
                    )
            except Exception as e:
                _friendly_gateway_error(e)
            else:
                st.session_state["last_timec_result"] = result

    timec_result = st.session_state.get("last_timec_result")
    if timec_result is not None:
        if not timec_result.retrieved_codes:
            st.warning(_t("timec.no_content_warning",
                "No relevant governance content found for this question -- it may not be "
                "covered by CORT, CCE, or the 2026 Amendment, or try rephrasing."
            ))
        else:
            if timec_result.grounded:
                st.success(
                    _t("timec.grounded_success", "Grounded (passed on attempt {attempts})")
                    .format(attempts=timec_result.attempts)
                )
            else:
                st.error(_t("timec.grounded_error",
                    "I couldn't find a grounded answer to this in the governance corpus -- "
                    "try rephrasing, or this may not be covered yet."
                ))
            st.write(timec_result.answer_text)
            st.caption(
                f"Excerpts offered: {timec_result.retrieved_codes} · "
                f"tokens in={timec_result.input_tokens} out={timec_result.output_tokens} · "
                f"{timec_result.latency_seconds:.2f}s"
            )
            with st.expander(_t("timec.citation_check", "Citation check")):
                for c in timec_result.grounding.citations:
                    if not c.verified:
                        st.write(f"❌ FABRICATED  `{c.code}`")
                        continue
                    flags = []
                    if c.superseded:
                        # c.replacement_code is resolved from
                        # superseded_by_provision_id (the real FK), not
                        # parsed out of supersession_note's free text -- see
                        # governance_retriever.get_citation_code_by_id's
                        # docstring for why that distinction matters (added
                        # 2026-12-04 after a stress test found CORT-R20's own
                        # note didn't name CORT26-R20 even though the FK did).
                        detail = f"replaced by {c.replacement_code}" if c.replacement_code else (
                            (c.node or {}).get("supersession_note") or ""
                        )
                        flags.append(f"⚠️ SUPERSEDED{f' ({detail})' if detail else ''}")
                    if c.partial_amendment:
                        flags.append("ℹ️ PARTIAL AMENDMENT — not the full current text")
                    flag_str = ("  " + "  ".join(flags)) if flags else ""
                    title = ""
                    if c.kind == "provision" and c.node and c.node.get("margin_title"):
                        title = f" — {c.node['margin_title']}"
                    elif c.kind == "schedule" and c.node:
                        title = f" — {c.node.get('schedule_ordinal', '')} Schedule"
                    st.write(f"✅  `{c.code}`{title}{flag_str}")

if selected == "Ask about CUE guidelines":
    # Mirrors "Ask about TIMEC rules" above (same answer_question() call,
    # same spinner -> grounded/not-grounded -> citation-expander flow). No
    # instrument picker here, since (unlike TIMEC's three instruments)
    # there's only ever meant to be one CUE instrument live by default --
    # but there IS a toggle between the two real candidates:
    #   - UGR_2014 (L.N. 76 of 2014) -- still the current, binding law as
    #     of 2026-12-11, confirmed with the user that the 2026 draft has
    #     NOT been gazetted/commenced yet.
    #   - UGR_2026 -- the draft Universities (General) Regulations, 2026,
    #     which would eventually revoke UGR_2014 once (if) it comes into
    #     force, but is not law yet.
    # Default is UGR_2014 so a plain question answers from current law;
    # the draft is opt-in via the toggle below, mirroring how TIMEC's own
    # "allow superseded" toggle keeps historical/superseded law opt-in
    # rather than the default.
    st.subheader(_t("cue.subheader", "Ask about CUE guidelines"))
    st.caption(_t("cue.caption",
        "Ask a plain-language question about the Commission for University Education's "
        "Universities Regulations, 2014 (L.N. 76 of 2014) -- the current, binding law. "
        "Every answer is grounded in real excerpts and checked before it's shown -- an "
        "answer the regulations can't support comes back as not grounded, never a guess."
    ))
    cue_query = st.text_input(
        _t("cue.your_question", "Your question"),
        placeholder=_t("cue.your_question_placeholder",
                        'e.g. "What are the requirements for establishing a university campus?"'),
        key="cue_query",
    )

    with st.expander(_t("cue.advanced", "Advanced")):
        cue_use_draft = st.checkbox(
            _t("cue.use_draft",
               "Use the 2026 draft Regulations instead (NOT YET IN FORCE -- "
               "only for checking what the pending draft would change)"),
            value=False,
            key="cue_use_draft",
        )
        cue_allow_superseded = st.checkbox(
            _t("cue.allow_superseded",
               "Allow citing superseded law (only for a deliberately historical question)"),
            value=False,
            key="cue_allow_superseded",
        )
        cue_top_k = st.number_input(
            _t("cue.excerpts_to_use", "Excerpts to use"),
            min_value=1, max_value=10, value=5, key="cue_top_k",
        )

    if cue_use_draft:
        st.warning(_t("cue.draft_warning",
            "⚠️ Showing the 2026 draft Universities (General) Regulations, which has NOT "
            "been gazetted or commenced. It is not currently binding law."
        ))

    if st.button(_t("cue.ask", "Ask"), type="primary") and cue_query:
        cue_instrument = "UGR_2026" if cue_use_draft else "UGR_2014"
        with st.spinner("Checking the Universities Regulations..."):
            try:
                with _cursor() as cur:
                    result = answer_question(
                        cur, _get_gateway(), cue_query, top_k=int(cue_top_k),
                        instrument_short_name=cue_instrument,
                        allow_superseded=cue_allow_superseded,
                        language=st.session_state["ui_language"],
                    )
            except Exception as e:
                _friendly_gateway_error(e)
            else:
                st.session_state["last_cue_result"] = result
                st.session_state["last_cue_instrument"] = cue_instrument

    cue_result = st.session_state.get("last_cue_result")
    if cue_result is not None:
        cue_instrument_label = (
            _t("cue.instrument_label_2026",
               "the draft Universities (General) Regulations, 2026 (not yet in force)")
            if st.session_state.get("last_cue_instrument") == "UGR_2026"
            else _t("cue.instrument_label_2014", "the Universities Regulations, 2014")
        )
        if not cue_result.retrieved_codes:
            st.warning(_t("cue.no_content_warning",
                "No relevant content found for this question in {instrument} -- it may not "
                "be covered yet, or try rephrasing."
            ).format(instrument=cue_instrument_label))
        else:
            if cue_result.grounded:
                st.success(
                    _t("cue.grounded_success", "Grounded (passed on attempt {attempts})")
                    .format(attempts=cue_result.attempts)
                )
            else:
                st.error(_t("cue.grounded_error",
                    "I couldn't find a grounded answer to this in the Universities Regulations "
                    "-- try rephrasing, or this may not be covered yet."
                ))
            st.write(cue_result.answer_text)
            st.caption(
                f"Excerpts offered: {cue_result.retrieved_codes} · "
                f"tokens in={cue_result.input_tokens} out={cue_result.output_tokens} · "
                f"{cue_result.latency_seconds:.2f}s"
            )
            with st.expander(_t("cue.citation_check", "Citation check")):
                for c in cue_result.grounding.citations:
                    if not c.verified:
                        st.write(f"❌ FABRICATED  `{c.code}`")
                        continue
                    flags = []
                    if c.superseded:
                        detail = f"replaced by {c.replacement_code}" if c.replacement_code else (
                            (c.node or {}).get("supersession_note") or ""
                        )
                        flags.append(f"⚠️ SUPERSEDED{f' ({detail})' if detail else ''}")
                    if c.partial_amendment:
                        flags.append("ℹ️ PARTIAL AMENDMENT — not the full current text")
                    flag_str = ("  " + "  ".join(flags)) if flags else ""
                    title = ""
                    if c.kind == "provision" and c.node and c.node.get("margin_title"):
                        title = f" — {c.node['margin_title']}"
                    elif c.kind == "schedule" and c.node:
                        title = f" — {c.node.get('schedule_ordinal', '')} Schedule"
                    st.write(f"✅  `{c.code}`{title}{flag_str}")

if selected == "TPAD Self-Assessment":
    st.subheader("TPAD Self-Assessment")
    st.caption(
        "Rate yourself against the 5 TPAD Teaching Standards, get flagged on anything low or "
        "slipping, and export an evidence portfolio to print or upload to the TPAD portal "
        "yourself -- there's no live portal integration. Subtotal/aggregate/annual scores "
        "aren't shown: the source TPAD tool never states the formula for turning a 1-5 rating "
        "into a score against an indicator's weight (see migration 006's note)."
    )

    st.markdown("##### 1. Your appraisal period")
    pcol1, pcol2, pcol3 = st.columns(3)
    with pcol1:
        tpad_name = st.text_input("Your name", key="tpad_name")
        tpad_tsc_no = st.text_input("TSC No. (optional)", key="tpad_tsc_no")
    with pcol2:
        tpad_institution = st.text_input("Institution (optional)", key="tpad_institution")
        tpad_designation = st.text_input("Designation (optional)", key="tpad_designation")
    with pcol3:
        tpad_period_start = st.date_input("Period start", value=date(date.today().year, 1, 1), key="tpad_period_start")
        tpad_period_end = st.date_input("Period end", value=date(date.today().year, 12, 31), key="tpad_period_end")

    if st.button("Start / resume this appraisal period") and tpad_name:
        with _cursor() as cur:
            teacher_id = get_or_create_teacher(cur, tpad_name)
            period_id = get_or_create_appraisal_period(
                cur, teacher_id, tsc_no=tpad_tsc_no or None, designation=tpad_designation or None,
                institution=tpad_institution or None, period_start=tpad_period_start, period_end=tpad_period_end,
            )
        st.session_state["tpad_period_id"] = period_id
        st.session_state["tpad_teacher_id"] = teacher_id
        st.success(f"Appraisal period ready ({tpad_period_start} to {tpad_period_end}).")

    tpad_period_id = st.session_state.get("tpad_period_id")
    if tpad_period_id is None:
        st.info("Enter your name and start an appraisal period above to continue.")
    else:
        tpad_term = st.radio("Term", ["T1", "T2", "T3"], horizontal=True, key="tpad_term")

        with _cursor() as cur:
            standards = get_standards_with_indicators(cur)
            existing_ratings = get_ratings(cur, tpad_period_id, term=tpad_term)
            gaps = flag_gaps(cur, tpad_period_id, tpad_term)
            incomplete = find_incomplete_ratings(cur, tpad_period_id, tpad_term)
            trends = detect_declining_trend(cur, tpad_period_id)

        # Rating/editing stays in its own (wider) column; readiness flags and
        # coaching output live in a persistent panel to the right instead of
        # interleaved with the rating widgets, so a long coaching paragraph
        # doesn't push the indicator you're editing further down the page.
        edit_col, coach_col = st.columns([2, 1])

        with edit_col:
            st.markdown("##### 2. Rate yourself, by term")
            for standard in standards:
                with st.expander(f"{standard.standard_number}  {standard.title}  (Wt-{standard.indicator_weight:g} "
                                  f"per indicator, Max {standard.max_score if standard.max_score is not None else '?'})"):
                    for indicator in standard.indicators:
                        current = existing_ratings.get((indicator.id, tpad_term), {}).get("appraisee_rating")
                        label = f"({indicator.ordinal}) {indicator.description}"
                        if indicator.duplicate_of_id is not None:
                            label += "  ⚠️ duplicated wording in the TSC source document"
                        options = ["(not yet rated)", 1, 2, 3, 4, 5]
                        index = options.index(current) if current in options else 0
                        st.selectbox(
                            label, options, index=index, key=f"tpad_rating_{tpad_term}_{indicator.id}",
                        )
                        st.text_input(
                            "Add evidence note (optional)", key=f"tpad_note_{tpad_term}_{indicator.id}",
                            placeholder="e.g. link or description of a lesson plan, observation record, etc.",
                        )

            if st.button("Save self-assessment", type="primary"):
                with _cursor() as cur:
                    for standard in standards:
                        for indicator in standard.indicators:
                            rating = st.session_state.get(f"tpad_rating_{tpad_term}_{indicator.id}")
                            if rating in (1, 2, 3, 4, 5):
                                upsert_rating(cur, tpad_period_id, indicator.id, tpad_term, appraisee_rating=rating)
                            note = st.session_state.get(f"tpad_note_{tpad_term}_{indicator.id}", "").strip()
                            if note:
                                add_evidence_note(cur, tpad_period_id, indicator.id, tpad_term, note)
                st.success("Self-assessment saved -- refresh the readiness panel on the right by re-selecting the term above.")

        with coach_col:
            st.markdown("##### 3. Readiness & coaching")
            # Fixed-height, bordered, independently-scrolling container: this panel
            # can hold several long coaching paragraphs without pushing page length
            # around, and scrolling it never moves the rating form in edit_col (and
            # vice versa) -- each has its own scroll position.
            with st.container(height=650, border=True):
                if incomplete:
                    st.info(f"{len(incomplete)} not yet rated for {tpad_term}.")

                low_gaps = [g for g in gaps if g.severity == "low"]
                watch_gaps = [g for g in gaps if g.severity == "watch"]
                if not gaps:
                    st.success(f"No flagged gaps for {tpad_term} so far.")
                else:
                    if low_gaps:
                        st.error(f"{len(low_gaps)} rated low (≤ 2/5):")
                        for g in low_gaps:
                            with st.container(border=True):
                                st.write(f"**{g.standard_title} ({g.ordinal})** — {g.appraisee_rating}/5")
                                if g.note:
                                    st.caption(g.note)
                                coaching_key = f"tpad_coaching_{tpad_term}_{g.indicator_id}"
                                if st.button("Get coaching ideas", key=f"tpad_coach_btn_{tpad_term}_{g.indicator_id}"):
                                    with _cursor() as cur:
                                        notes_rows = [
                                            n for n in [st.session_state.get(f"tpad_note_{tpad_term}_{g.indicator_id}", "")]
                                            if n
                                        ]
                                    with st.spinner("Generating coaching suggestions..."):
                                        try:
                                            result = generate_micro_coaching(
                                                _get_gateway(), g, evidence_notes=notes_rows or None,
                                                language=st.session_state["ui_language"],
                                            )
                                        except Exception as e:
                                            _friendly_gateway_error(e)
                                        else:
                                            st.session_state[coaching_key] = result.suggestion_text
                                if coaching_key in st.session_state:
                                    st.info(st.session_state[coaching_key])
                    if watch_gaps:
                        st.warning(f"{len(watch_gaps)} to keep an eye on (3/5):")
                        for g in watch_gaps:
                            st.write(f"- {g.standard_title} ({g.ordinal}) — {g.appraisee_rating}/5")

                if trends:
                    st.warning("Declining trend across terms:")
                    for t in trends:
                        st.write(f"- {t.standard_title} ({t.ordinal}): {t.ratings_by_term} (dropped {t.drop})")

                st.markdown("---")
                st.caption(
                    "Holton/CIPP Product signal: a snapshot of this teacher's current TPAD standing, "
                    "recorded so it can be compared against earlier snapshots later to see whether "
                    "support is correlating with improvement."
                )
                if st.button("Record progress snapshot", key="tpad_record_product"):
                    tpad_teacher_id = st.session_state.get("tpad_teacher_id")
                    if tpad_teacher_id is None:
                        st.warning("Start/resume an appraisal period above first.")
                    else:
                        try:
                            with _cursor() as cur:
                                snapshot_id = record_product_signal(cur, tpad_teacher_id)
                        except Exception as exc:
                            st.warning(f"Snapshot wasn't recorded ({type(exc).__name__}).")
                        else:
                            if snapshot_id is None:
                                st.info("Nothing to snapshot yet -- rate at least one indicator first.")
                            else:
                                st.success("Progress snapshot recorded.")

        st.markdown("##### 4. Annual Learners Progress (optional)")
        lcol1, lcol2, lcol3, lcol4, lcol5 = st.columns(5)
        with lcol1:
            lp_subject = st.text_input("Subject", key="tpad_lp_subject")
        with lcol2:
            lp_class = st.text_input("Class/Form", key="tpad_lp_class")
        with lcol3:
            lp_prev = st.number_input("Previous year mean", value=0.0, key="tpad_lp_prev")
        with lcol4:
            lp_target = st.number_input("Target mean", value=0.0, key="tpad_lp_target")
        with lcol5:
            lp_current = st.number_input("Current term mean", value=0.0, key="tpad_lp_current")
        if st.button("Add learner progress row") and lp_subject and lp_class:
            with _cursor() as cur:
                upsert_learner_progress(
                    cur, tpad_period_id, tpad_term, lp_subject, lp_class,
                    previous_year_mean=lp_prev, target_mean_score=lp_target, current_term_mean=lp_current,
                    deviation=lp_current - lp_target,
                )
            st.success(f"Added {lp_subject} / {lp_class} for {tpad_term}.")

        st.markdown("##### 5. Export evidence portfolio")
        ecol1, ecol2 = st.columns(2)
        with ecol1:
            if st.button("Prepare PDF"):
                with _cursor() as cur, tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                    export_portfolio_pdf(cur, tpad_period_id, tmp.name)
                    st.session_state["tpad_pdf_bytes"] = Path(tmp.name).read_bytes()
            if st.session_state.get("tpad_pdf_bytes"):
                st.download_button(
                    "Download PDF", data=st.session_state["tpad_pdf_bytes"],
                    file_name="tpad_evidence_portfolio.pdf", mime="application/pdf",
                )
        with ecol2:
            if st.button("Prepare Word document"):
                with _cursor() as cur, tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                    export_portfolio_docx(cur, tpad_period_id, tmp.name)
                    st.session_state["tpad_docx_bytes"] = Path(tmp.name).read_bytes()
            if st.session_state.get("tpad_docx_bytes"):
                st.download_button(
                    "Download Word document", data=st.session_state["tpad_docx_bytes"],
                    file_name="tpad_evidence_portfolio.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )

if selected == "Training Simulator":
    st.subheader(_t("ts.subheader", "Training Simulator"))
    st.caption(_t("ts.caption",
        "Practice a roleplay scenario for reflective coaching, or work through a scenario your "
        "trainer has assigned ahead of a training event. Every assigned-scenario question and "
        "piece of feedback is grounded in the real knowledge base and checked before it's shown; "
        "the classroom roleplay mode stays informal practice coaching, never a score."
    ))

    # 2026-12-14 redesign: the separate "Your name"/"Your role" fields that
    # used to live on this tab are gone -- identity now comes from the
    # Session Card in the sidebar, shared with every other page. Switching
    # the name there is what used to trigger "Set up / switch trainee".
    sim_trainee_id = session_user_id
    if st.session_state.get("_ts_last_trainee_id") != sim_trainee_id:
        st.session_state["_ts_last_trainee_id"] = sim_trainee_id
        st.session_state.pop("sim_session", None)
        st.session_state.pop("ts_question", None)
        st.session_state.pop("ts_feedback", None)

    if sim_trainee_id is None:
        st.info(_t("cs.enter_name_role", "Enter your name in the Session card (left) to start a scenario."))
    else:
        _TS_CLASSROOM = "classroom"
        _TS_ASSIGNED = "assigned"
        ts_mode = st.selectbox(
            _t("ts.scenario_type_label", "Scenario"),
            [_TS_CLASSROOM, _TS_ASSIGNED], key="ts_mode",
            format_func=lambda o: (
                _t("ts.scenario_type_classroom", "Classroom simulator") if o == _TS_CLASSROOM
                else _t("ts.scenario_type_assigned", "Assigned scenario")
            ),
        )

        if ts_mode == _TS_CLASSROOM:

            sim_session = st.session_state.get("sim_session")

            if sim_session is None:
                with _cursor() as cur:
                    scenarios = list_scenarios(cur)
                by_category: dict[str, list[dict]] = {}
                for s in scenarios:
                    by_category.setdefault(s["category"], []).append(s)

                st.markdown(f"##### {_t('cs.pick_scenario', 'Pick a scenario')}")
                # _WRITE_OWN is a stable English sentinel used for comparisons below
                # -- translated for DISPLAY only, via format_func, so the toggle
                # doesn't break this logic the way baking the translated text
                # straight into `options` would (scenario titles themselves, from
                # the DB, are left untranslated either way -- out of scope here,
                # same as the rest of the seeded scenario bank).
                _WRITE_OWN = "(write my own scenario)"
                options = [_WRITE_OWN]
                option_to_scenario = {}
                for category, items in by_category.items():
                    for s in items:
                        label = f"[{category}] {s['title']}"
                        options.append(label)
                        option_to_scenario[label] = s
                chosen = st.selectbox(
                    "Scenario", options, key="sim_scenario_choice",
                    format_func=lambda o: _t("cs.write_own_scenario", _WRITE_OWN) if o == _WRITE_OWN else o,
                )

                sim_scenario_id = None
                sim_custom_title = None
                sim_custom_text = None
                start_clicked = False
                if chosen == _WRITE_OWN:
                    # Title and description are two separate fields: the title is just a short
                    # label for the session header and logbook entries (like the seeded
                    # scenarios' own title), while the description is the actual situation text
                    # sent to the roleplay character as its scenario setup. Both live inside one
                    # st.form with the submit button, so they're sent to the server together in
                    # a single request rather than as separate widget events that can race on
                    # click.
                    with st.form("sim_start_custom_form", clear_on_submit=False):
                        sim_custom_title = st.text_input(
                            _t("cs.scenario_title_label",
                               "Scenario title (a short label, e.g. \"Learner caught copying homework\")"),
                            key="sim_custom_title",
                        )
                        sim_custom_text = st.text_area(
                            _t("cs.describe_situation", "Describe the situation (who's involved, what's happening)"),
                            key="sim_custom_scenario",
                        )
                        start_clicked = st.form_submit_button(_t("cs.start_scenario", "Start scenario"), type="primary")
                else:
                    scenario = option_to_scenario[chosen]
                    sim_scenario_id = scenario["id"]
                    st.info(scenario["scenario_setup"])
                    if scenario["is_illustrative"]:
                        st.caption(_t("cs.illustrative_note", "Illustrative starter scenario, not an official document."))
                    start_clicked = st.button(_t("cs.start_scenario", "Start scenario"), type="primary", key="sim_start")

                if start_clicked:
                    if sim_scenario_id is None and not sim_custom_text:
                        st.warning(_t("cs.pick_warn", "Pick a scenario or describe your own first."))
                    else:
                        try:
                            with _cursor() as cur:
                                gw = _get_gateway()
                                result = start_session(
                                    cur, gw, sim_trainee_id,
                                    scenario_id=sim_scenario_id,
                                    custom_scenario_text=sim_custom_text or None,
                                    language=st.session_state["ui_language"],
                                )
                        except Exception as e:
                            _friendly_gateway_error(e)
                        else:
                            st.session_state["sim_session"] = result
                            st.session_state["sim_scenario_label"] = (
                                chosen if chosen != _WRITE_OWN
                                else (sim_custom_title or (sim_custom_text or "")[:60])
                            )
                            st.rerun()
            else:
                st.markdown(
                    f"##### {_t('cs.scenario_label_prefix', 'Scenario:')} "
                    f"{st.session_state.get('sim_scenario_label', '')}"
                )
                for turn in sim_session.transcript:
                    speaker = "assistant" if turn.role == "character" else "user"
                    with st.chat_message(speaker):
                        st.write(turn.text)

                if not sim_session.ended:
                    # Keyed on the turn count rather than a fixed key: each new turn gets a fresh,
                    # empty widget on the rerun below, so the box clears without writing to a
                    # widget's session_state key after it's already been instantiated (Streamlit
                    # forbids that -- see StreamlitWidgetAlreadyInstantiatedError).
                    sim_reply_key = f"sim_reply_text_{len(sim_session.transcript)}"
                    sim_reply = st.text_input(_t("cs.your_response", "Your response, in role as the teacher"),
                                               key=sim_reply_key)
                    rcol1, rcol2 = st.columns(2)
                    with rcol1:
                        if st.button(_t("cs.send", "Send"), key="sim_send") and sim_reply:
                            try:
                                with _cursor() as cur:
                                    gw = _get_gateway()
                                    result = continue_session(
                                        cur, gw, sim_session.session_id, sim_reply,
                                        language=st.session_state["ui_language"],
                                    )
                            except Exception as e:
                                _friendly_gateway_error(e)
                            else:
                                st.session_state["sim_session"] = result
                                st.rerun()
                    with rcol2:
                        if st.button(_t("cs.end_scenario", "End scenario & get feedback"), key="sim_end"):
                            try:
                                with _cursor() as cur:
                                    gw = _get_gateway()
                                    result = end_session(
                                        cur, gw, sim_session.session_id,
                                        language=st.session_state["ui_language"],
                                    )
                            except Exception as e:
                                _friendly_gateway_error(e)
                            else:
                                st.session_state["sim_session"] = result
                                st.rerun()
                else:
                    st.markdown(f"##### {_t('cs.reflective_feedback', 'Reflective feedback')}")
                    st.caption(_t("cs.reflective_caption",
                                  "Informal practice coaching -- not an official TSC/TTC/DTE assessment or score."))
                    st.info(sim_session.feedback_text)

                    with st.expander(_t("cs.mentor_remarks_expander",
                            "Mentor remarks (what will be shown if you save this to the logbook)")):
                        st.caption(_t("cs.mentor_remarks_caption",
                            "Informal practice-review notes, not a score or an official TSC/TTC/DTE assessment. "
                            "Where it genuinely applies, a remark is backed by a real, verified citation from the "
                            "Code of Regulations/Conduct corpus -- most scenarios won't have one, which is expected, "
                            "not a gap."
                        ))
                        if sim_session.mentor_remarks:
                            st.write(sim_session.mentor_remarks)
                            if sim_session.mentor_remarks_citations:
                                st.caption(_t("cs.mentor_remarks_citations_caption",
                                              "Verified citations -- expand to read the clause word-for-word:"))
                                _render_citation_clauses(sim_session.mentor_remarks_citations)
                            else:
                                st.caption(_t("cs.mentor_remarks_no_citations",
                                              "No governance citations applied to this scenario."))
                            if sim_session.mentor_remarks_grounded is False:
                                st.warning(_t("cs.mentor_remarks_unverified_warning",
                                    "A citation here could not be verified even after a retry -- treat this as "
                                    "unverified and double-check before relying on it."
                                ))
                        else:
                            st.caption(_t("cs.mentor_remarks_not_generated", "Not generated."))

                    lcol1, lcol2 = st.columns(2)
                    with lcol1:
                        if st.button(_t("cs.save_to_logbook", "Save transcript to practicum logbook"),
                                     key="sim_save_logbook"):
                            with _cursor() as cur:
                                _record_input_signal_if_first_entry(cur, sim_trainee_id)
                                entry_id = create_logbook_entry(
                                    cur, trainee_id=sim_trainee_id, entry_type="simulation_transcript",
                                    title=f"Simulation: {st.session_state.get('sim_scenario_label', '')}",
                                    simulation_session_id=sim_session.session_id,
                                )
                            st.success(
                                _t("cs.saved_to_logbook", "Saved to your practicum logbook (entry {entry_id}).")
                                .format(entry_id=entry_id)
                            )
                    with lcol2:
                        if st.button(_t("cs.start_new_scenario", "Start a new scenario"), key="sim_restart"):
                            st.session_state.pop("sim_session", None)
                            st.rerun()
        else:
            # "Assigned scenario" mode (added 2026-12-14) -- grounded quiz flow
            # driven entirely by app.authoring.training_simulator. See that
            # module's own docstring for the grounding/retry discipline behind
            # every question and every piece of feedback shown here.
            #
            # UI (reworked 2026-12-14 per the user's request): a plain list of
            # rows instead of a "pick one" dropdown -- each row shows its own
            # status tag, posted/due dates (due date turns red with a hover
            # tooltip when overdue -- computed, never stored, see
            # training_simulator._assignment_status_label), and an expander
            # with the description plus either a Start/Continue or a Review
            # button. A completed row also gets a green tick next to its
            # title so it reads as done at a glance even with the tag.
            with _cursor() as cur:
                ts_assigned = list_assigned_scenarios(cur, sim_trainee_id)

            if not ts_assigned:
                st.info(_t("ts.no_assigned_scenarios", "No scenarios have been assigned to you yet."))
            else:
                for a in ts_assigned:
                    ts_assignment_id = a["assignment_id"]
                    ts_question = st.session_state.get("ts_question")
                    ts_feedback = st.session_state.get("ts_feedback")
                    # FIX (2026-12-14): submitting the LAST answer flips the assignment's DB status to
                    # 'completed' in the very same request that generated its feedback -- checking for a
                    # live in-session question/feedback exchange FIRST (rather than branching on the
                    # stored status first) means that last feedback (and the summary generated alongside
                    # it) still gets shown before the row collapses to its plain completed state.
                    ts_has_live_session = (
                        ts_question is not None and ts_question.assignment_id == ts_assignment_id
                    )
                    ts_is_reviewing = st.session_state.get("ts_reviewing") == ts_assignment_id
                    ts_row_active = ts_has_live_session or ts_is_reviewing

                    with st.container(border=True):
                        row_title_col, row_tag_col = st.columns([4, 1])
                        with row_title_col:
                            tick = "✅ " if a["status"] == "completed" else ""
                            st.markdown(f"**{tick}{a['title']}**")
                        with row_tag_col:
                            st.markdown(_ts_status_tag_html(a["status"]), unsafe_allow_html=True)
                        st.markdown(_ts_dates_line_html(a), unsafe_allow_html=True)

                        with st.expander(_t("ts.view_details", "View details"), expanded=ts_row_active):
                            st.write(a["description"])

                            if a["status"] == "completed":
                                if not ts_is_reviewing:
                                    if st.button(_t("ts.review_results", "Review your results"),
                                                 key=f"ts_review_{ts_assignment_id}"):
                                        st.session_state["ts_reviewing"] = ts_assignment_id
                                        st.rerun()
                            elif not ts_has_live_session:
                                if st.button(_t("ts.start_continue", "Start / continue"),
                                             key=f"ts_start_{ts_assignment_id}"):
                                    try:
                                        with _cursor() as cur:
                                            gw = _get_gateway()
                                            ts_q = get_or_start_question(
                                                cur, gw, ts_assignment_id,
                                                language=st.session_state["ui_language"],
                                            )
                                    except Exception as e:
                                        _friendly_gateway_error(e)
                                    else:
                                        st.session_state["ts_question"] = ts_q
                                        st.session_state.pop("ts_feedback", None)
                                        st.rerun()

                            if ts_is_reviewing:
                                _render_assignment_review(ts_assignment_id)
                                if st.button(_t("ts.close_review", "Close"),
                                             key=f"ts_close_review_{ts_assignment_id}"):
                                    st.session_state.pop("ts_reviewing", None)
                                    st.rerun()

                            if ts_has_live_session:
                                if ts_question.completed:
                                    st.success(_t("ts.already_completed",
                                                   "You've completed this scenario. Nice work!"))
                                else:
                                    # 2026-12-14 redesign: the single running block below is now 4
                                    # distinct cards -- Scenario Header (completion badge + progress
                                    # bar), Scenario Prompt (citation chip), Your Answer, and a
                                    # green-accented Grounded Coaching Feedback card -- rather than
                                    # one undifferentiated column of widgets.
                                    with st.container(key=f"card_ts_header_{ts_assignment_id}", border=True):
                                        hcol1, hcol2 = st.columns([3, 1])
                                        with hcol1:
                                            st.markdown(
                                                f"**{_t('ts.question_label', 'Question {n} of {total}').format(n=ts_question.question_number, total=ts_question.total_questions)}**"
                                            )
                                        with hcol2:
                                            st.markdown(_ts_status_tag_html("in_progress"), unsafe_allow_html=True)
                                        st.progress(
                                            (ts_question.question_number - 1) / max(ts_question.total_questions, 1)
                                        )

                                    with st.container(key=f"card_ts_prompt_{ts_assignment_id}", border=True):
                                        st.markdown(f"##### {_t('ts.prompt_header', 'Scenario Prompt')}")
                                        st.write(ts_question.question_text)
                                        if ts_question.citations:
                                            chip_html = " ".join(
                                                f"<span class='baptista-pill baptista-pill--category'>{c}</span>"
                                                for c in ts_question.citations
                                            )
                                            st.markdown(chip_html, unsafe_allow_html=True)

                                    if (ts_feedback is not None
                                            and ts_feedback["question_number"] == ts_question.question_number):
                                        ts_fb_result = ts_feedback["result"]
                                        if ts_fb_result.completed:
                                            # The last question's answer/feedback was already persisted
                                            # by submit_answer() before this rerun -- rendered via the
                                            # shared reviewer (full Q&A history + the grounded summary,
                                            # generated here on this first view and cached for the
                                            # trainer/any later visit) rather than re-displaying just
                                            # this one question's feedback alone.
                                            st.success(_t("ts.scenario_complete", "Scenario complete -- nice work!"))
                                            _render_assignment_review(ts_assignment_id)
                                            if st.button(_t("ts.done", "Done"),
                                                         key=f"ts_done_{ts_assignment_id}"):
                                                st.session_state.pop("ts_question", None)
                                                st.session_state.pop("ts_feedback", None)
                                                st.session_state.pop("ts_reviewing", None)
                                                st.rerun()
                                        else:
                                            with st.container(key=f"card_feedback_green_{ts_assignment_id}",
                                                               border=True):
                                                st.markdown(
                                                    f"##### \U0001f331 {_t('ts.feedback_header', 'Grounded Coaching Feedback')}"
                                                )
                                                if not ts_fb_result.grounded:
                                                    st.warning(_t("ts.feedback_unverified_warning",
                                                        "A citation here could not be verified even after a "
                                                        "retry -- treat this as unverified and double-check "
                                                        "before relying on it."
                                                    ))
                                                st.write(ts_fb_result.feedback_text)
                                                if ts_fb_result.citations:
                                                    st.caption(_t("ts.verified_citations_caption",
                                                                  "Verified citations -- expand to read the "
                                                                  "clause word-for-word:"))
                                                    _render_citation_clauses(ts_fb_result.citations)
                                            if st.button(_t("ts.next_question", "Next question"),
                                                         key=f"ts_next_question_{ts_assignment_id}"):
                                                st.session_state["ts_question"] = ts_fb_result.next_question
                                                st.session_state.pop("ts_feedback", None)
                                                st.rerun()
                                    else:
                                        with st.container(key=f"card_ts_answer_{ts_assignment_id}", border=True):
                                            st.markdown(f"##### {_t('ts.your_answer', 'Your Answer')}")
                                            ts_answer_key = f"ts_answer_{ts_assignment_id}_{ts_question.question_number}"
                                            ts_answer = st.text_area(_t("ts.your_answer", "Your answer"),
                                                                      key=ts_answer_key, label_visibility="collapsed")
                                            if st.button(_t("ts.submit_answer", "Submit answer"),
                                                         key=f"ts_submit_answer_{ts_assignment_id}") and ts_answer:
                                                try:
                                                    with _cursor() as cur:
                                                        gw = _get_gateway()
                                                        ts_result = submit_answer(
                                                            cur, gw, ts_assignment_id, ts_answer,
                                                            language=st.session_state["ui_language"],
                                                        )
                                                except Exception as e:
                                                    _friendly_gateway_error(e)
                                                else:
                                                    st.session_state["ts_feedback"] = {
                                                        "question_number": ts_question.question_number,
                                                        "result": ts_result,
                                                    }
                                                    st.rerun()


if selected == "Create Training Scenario":
    # Trainer-facing authoring tab for the "Assigned scenario" mode above
    # (app.authoring.training_simulator, migration 018). No real
    # trainer/auth system yet -- same get_or_create_teacher() placeholder
    # pattern as every other identity in this project -- and no security-
    # group targeting yet either (per the user's 2026-12-14 decision,
    # explicitly future work): a scenario is pushed to individually-picked
    # existing trainees.
    st.subheader(_t("tsa.subheader", "Create Training Scenario"))
    st.caption(_t("tsa.caption",
        "Author a knowledge-base-grounded scenario and push it to trainees ahead of a training "
        "event. Every question the co-pilot asks is drawn only from the instrument(s) you pick "
        "below, and checked against the real corpus before it's shown -- never invented."
    ))

    tsa_trainer_name = st.text_input(_t("tsa.your_name", "Your name (trainer)"), key="tsa_trainer_name")
    if st.button(_t("tsa.set_trainer", "Set trainer"), key="tsa_set_trainer") and tsa_trainer_name:
        with _cursor() as cur:
            st.session_state["tsa_trainer_id"] = get_or_create_teacher(cur, tsa_trainer_name, role="trainer")

    tsa_trainer_id = st.session_state.get("tsa_trainer_id")
    if tsa_trainer_id is None:
        st.info(_t("tsa.enter_name", "Enter your name above to create or review scenarios."))
    else:
        st.markdown(f"##### {_t('tsa.new_scenario_header', 'New scenario')}")
        with st.form("tsa_create_form", clear_on_submit=True):
            tsa_title = st.text_input(
                _t("tsa.scenario_title", "Scenario / training objective title"), key="tsa_title",
            )
            tsa_description = st.text_area(
                _t("tsa.description_goal", "Description and goal (what this scenario should assess, and why)"),
                key="tsa_description",
            )
            with _cursor() as cur:
                tsa_instruments = list_instruments(cur)
            tsa_instrument_options = {
                f"{i['full_title']} ({i['short_name']})"
                + (f" -- {_t('tsa.not_in_force_flag', 'DRAFT, NOT YET IN FORCE')}" if not i["in_force"] else ""):
                i["short_name"]
                for i in tsa_instruments
            }
            tsa_chosen_instrument_labels = st.multiselect(
                _t("tsa.kb_scope", "Knowledge-base scope (which ingested document(s) this scenario draws on)"),
                list(tsa_instrument_options.keys()), key="tsa_instrument_labels",
            )
            tcol1, tcol2 = st.columns(2)
            with tcol1:
                tsa_num_questions = st.number_input(
                    _t("tsa.num_questions", "Number of questions"),
                    min_value=1, max_value=20, value=5, key="tsa_num_questions",
                )
            with tcol2:
                tsa_due_date = st.date_input(_t("tsa.due_date", "Due date"), key="tsa_due_date")

            with _cursor() as cur:
                tsa_trainees = list_trainees(cur)
            tsa_trainee_options = {f"{t['full_name']} ({t['role']})": t["id"] for t in tsa_trainees}
            tsa_chosen_trainee_labels = st.multiselect(
                _t("tsa.push_to", "Push to"), list(tsa_trainee_options.keys()), key="tsa_trainee_labels",
            )
            tsa_create_clicked = st.form_submit_button(
                _t("tsa.create_and_push", "Create & push"), type="primary",
            )

        if tsa_create_clicked:
            if not tsa_title or not tsa_description:
                st.warning(_t("tsa.title_desc_warn", "Give the scenario a title and a description/goal first."))
            elif not tsa_chosen_instrument_labels:
                st.warning(_t("tsa.kb_scope_warn", "Pick at least one knowledge-base document to scope this to."))
            elif not tsa_chosen_trainee_labels:
                st.warning(_t("tsa.push_to_warn", "Pick at least one trainee to push this scenario to."))
            else:
                instrument_short_names = [tsa_instrument_options[label] for label in tsa_chosen_instrument_labels]
                trainee_ids = [tsa_trainee_options[label] for label in tsa_chosen_trainee_labels]
                with _cursor() as cur:
                    tsa_scenario_id = create_scenario(
                        cur, trainer_id=tsa_trainer_id, title=tsa_title, description=tsa_description,
                        num_questions=int(tsa_num_questions), due_date=tsa_due_date,
                        instrument_short_names=instrument_short_names,
                    )
                    assign_scenario(cur, tsa_scenario_id, trainee_ids)
                st.success(
                    _t("tsa.created_success", "Scenario created and pushed to {n} trainee(s).")
                    .format(n=len(trainee_ids))
                )

        st.divider()
        st.markdown(f"##### {_t('tsa.your_scenarios_header', 'Scenarios you have created')}")
        with _cursor() as cur:
            tsa_mine = list_scenarios_by_trainer(cur, tsa_trainer_id)
        if not tsa_mine:
            st.caption(_t("tsa.no_scenarios_yet", "You haven't created any scenarios yet."))
        else:
            for s in tsa_mine:
                with st.container(border=True):
                    st.markdown(f"**{s['title']}**")
                    st.caption(s["description"])
                    st.write(
                        _t("tsa.scenario_summary",
                           "Due {due} · {n} question(s) · completed by {completed}/{assigned} trainee(s)")
                        .format(due=s["due_date"], n=s["num_questions"],
                                completed=s["completed_count"], assigned=s["assigned_count"])
                    )

                    # Per-trainee responses, feedback, and areas of improvement (added 2026-12-14,
                    # per the user's request) -- same shared reviewer the trainee's own "review my
                    # results" view uses (_render_assignment_review), so the trainer sees exactly
                    # what the trainee sees, nothing separately embellished for either audience.
                    with _cursor() as cur:
                        tsa_assignments = list_assignments_for_scenario(cur, s["id"])
                    if not tsa_assignments:
                        st.caption(_t("tsa.not_pushed_yet", "Not pushed to anyone yet."))
                    else:
                        _TSA_STATUS_LABELS = {
                            "pending": _t("ts.status_pending", "Pending"),
                            "in_progress": _t("ts.status_in_progress", "In progress"),
                            "completed": _t("ts.status_completed", "Completed"),
                            "overdue": _t("ts.status_overdue", "Overdue"),
                        }
                        for a in tsa_assignments:
                            status_label = _TSA_STATUS_LABELS.get(a["display_status"], a["display_status"])
                            with st.expander(f"{a['trainee_name']} — {status_label}"):
                                _render_assignment_review(a["assignment_id"])


def _render_unassigned_mentor_gate() -> str | None:
    """Shared name-entry gate for the "Unassigned Submissions" and "Reported
    Blockers" pages -- they're grouped together in the same sidebar tile, so
    entering a name on either one carries over to the other, but NOT to
    Practicum Logbook -> Mentor (a separate, unrelated page -- see that
    section's own note on why its identity is kept decoupled). Returns the
    mentor id, or None if no name has been committed yet (caller should show
    its own "enter your name" prompt in that case)."""
    mcol1 = st.columns(1)[0]
    with mcol1:
        unassigned_mentor_name = st.text_input(_t("common.your_name", "Your name"),
                                                key="lb_unassigned_mentor_name")
    if st.button(_t("gate.view_queue", "View queue"), key="lb_unassigned_mentor_go") and unassigned_mentor_name:
        with _cursor() as cur:
            st.session_state["lb_unassigned_mentor_id"] = get_or_create_teacher(
                cur, unassigned_mentor_name, role="mentor",
            )
    return st.session_state.get("lb_unassigned_mentor_id")


if selected == "Unassigned Submissions":
    st.subheader(_t("unassigned.subheader", "Unassigned Submissions"))
    st.caption(_t("unassigned.caption",
        "Practicum logbook entries nobody has picked up yet -- the mentor review queue. Your name "
        "here is asked separately from Practicum Logbook -> Mentor, so this page (like that one) "
        "stays blank until it's entered here; it's shared with the Reported Blockers page right "
        "below, since both sit in the same group."
    ))

    lb_mentor_id = _render_unassigned_mentor_gate()
    if lb_mentor_id is None:
        st.info(_t("unassigned.enter_name", "Enter your name above to view unassigned submissions."))
    else:
        with _cursor() as cur:
            unassigned = get_unassigned_entries(cur, status="submitted")
        st.markdown(f"##### {_t('unassigned.count_header', 'Unassigned submissions ({count})').format(count=len(unassigned))}")
        if not unassigned:
            st.caption(_t("unassigned.none", "No unassigned submissions."))
        for entry in unassigned:
            with st.container(border=True):
                title_line = f"**[{entry['entry_type']}] {entry['title']}**"
                if _is_overdue(entry["submitted_at"]):
                    title_line += f"&nbsp;&nbsp;:red[**{_t('unassigned.overdue_tag', 'OVERDUE')}**]"
                st.markdown(title_line)
                st.caption(
                    _t("unassigned.submitted_by", "Submitted by {name} ({role}) on {date}").format(
                        name=entry["trainee_name"], role=entry["trainee_role"],
                        date=_format_timestamp(entry["submitted_at"]),
                    )
                )
                if st.button(_t("unassigned.assign_to_me", "Assign to me"), key=f"lb_assign_{entry['id']}"):
                    with _cursor() as cur:
                        assign_mentor(cur, entry["id"], lb_mentor_id)
                    st.rerun()

if selected == "Blockers & Insights":
    # 2026-12-14 redesign: "Reported Blockers" (raw per-entry feed, mentor
    # name-gated) and "Blocker Insights" (aggregate dashboard, no gate)
    # merged into one unified page -- a 3-card KPI strip, a horizontal bar
    # chart with right-aligned labels (category counts), and a searchable
    # feed with category pills, instead of two separate pages covering the
    # same underlying evaluation_telemetry rows. The aggregate strip/chart
    # need no name gate (same as the old Blocker Insights); the per-entry
    # feed below still asks for a name via the shared mentor gate, same
    # access rule as before, just inline on this one page now.
    st.subheader(_t("blockers_insights.subheader", "Blockers & Insights"))
    st.caption(_t("blockers_insights.caption",
        "Holton/CIPP Process signals -- environmental blockers trainees have reported (class size, "
        "missing resources, workload, etc.), both as an aggregate pattern and as the raw per-entry feed."
    ))

    with _cursor() as cur:
        all_blockers = get_reported_blockers(cur, limit=2000)

    if not all_blockers:
        st.caption(_t("blockers_insights.none", "No blockers reported yet."))
    else:
        unique_trainees = {b["trainee_id"] for b in all_blockers}
        category_counts: dict[str, int] = {}
        for b in all_blockers:
            # Category VALUES themselves (e.g. "Class size") are left
            # untranslated here even in Kiswahili mode -- see strings.py's
            # module docstring on why (they're stored data charted below,
            # not UI chrome).
            cats = b["categories"] or [_t("common.uncategorized", "Uncategorized")]
            for c in cats:
                category_counts[c] = category_counts.get(c, 0) + 1
        top_category = max(category_counts.items(), key=lambda kv: kv[1])[0] if category_counts else "--"

        kcol1, kcol2, kcol3 = st.columns(3)
        with kcol1:
            with st.container(key="card_kpi_total", border=True):
                st.caption(_t("blockers_insights.total_metric", "Total Blockers"))
                st.markdown(f"<span class='baptista-kpi-value' style='font-size:2rem; font-weight:700;'>"
                            f"{len(all_blockers)}</span>", unsafe_allow_html=True)
        with kcol2:
            with st.container(key="card_kpi_trainees", border=True):
                st.caption(_t("blockers_insights.unique_trainees_metric", "Trainees Reporting"))
                st.markdown(f"<span class='baptista-kpi-value' style='font-size:2rem; font-weight:700;'>"
                            f"{len(unique_trainees)}</span>", unsafe_allow_html=True)
        with kcol3:
            with st.container(key="card_kpi_top_theme", border=True):
                st.caption(_t("blockers_insights.top_theme_metric", "Top Theme"))
                st.markdown(f"<span class='baptista-kpi-value' style='font-size:1.4rem; font-weight:700;'>"
                            f"{top_category}</span>", unsafe_allow_html=True)

        st.write("")
        st.markdown(f"##### {_t('blockers_insights.by_category', 'By category')}")
        st.caption(_t("blockers_insights.by_category_caption",
            "A single blocker can carry more than one category, so these can sum to more than the total."))
        max_count = max(category_counts.values()) if category_counts else 1
        for cat, count in sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True):
            bcol1, bcol2, bcol3 = st.columns([2, 6, 1])
            with bcol1:
                st.caption(cat)
            with bcol2:
                pct = int(100 * count / max_count)
                st.markdown(
                    f"<div style='background:var(--baptista-border); border-radius:4px; height:14px;'>"
                    f"<div style='background:var(--baptista-accent); width:{pct}%; height:14px; "
                    f"border-radius:4px;'></div></div>",
                    unsafe_allow_html=True,
                )
            with bcol3:
                st.markdown(f"<span class='baptista-tabular'>{count}</span>", unsafe_allow_html=True)

        st.write("")
        st.markdown(f"##### {_t('blockers_insights.feed_header', 'Trainee blocker feed')}")
        search_term = st.text_input(
            _t("blockers_insights.search_placeholder", "Search blockers by trainee or text"),
            key="blockers_search",
        )
        all_categories = sorted(category_counts.keys())
        category_filter = st.multiselect(
            _t("blockers_insights.filter_category", "Filter by category"), all_categories,
            key="blockers_category_filter",
        )
        for b in all_blockers:
            if search_term and search_term.lower() not in (b["trainee_name"] + " " + b["text"]).lower():
                continue
            if category_filter and not (set(b["categories"] or []) & set(category_filter)):
                continue
            with st.container(border=True):
                pills = " ".join(
                    f"<span class='baptista-pill baptista-pill--category'>{c}</span>"
                    for c in (b["categories"] or [_t("common.uncategorized", "Uncategorized")])
                )
                st.markdown(f"**{b['trainee_name']}** ({b['trainee_role']}) &nbsp; {pills}",
                            unsafe_allow_html=True)
                st.write(b["text"])
                st.caption(_format_timestamp(b["recorded_at"]))

if selected == "Practicum Logbook":
    st.subheader(_t("logbook.subheader", "Practicum Logbook"))
    st.caption(_t("logbook.caption",
        "Async remote review: trainees submit notes, lesson-plan reviews, and simulation transcripts; "
        "mentors/lecturers comment and set a review status. There's no fixed rubric behind this -- status "
        "is just a simple review-state marker a mentor sets after reading an entry."
    ))

    logbook_view = st.radio(
        _t("logbook.i_am_a", "I am a..."),
        ["Trainee", "Mentor", "Admin"], horizontal=True, key="logbook_view",
        format_func=lambda v: {
            "Trainee": _t("logbook.role_trainee", "Trainee"),
            "Mentor": _t("logbook.role_mentor", "Mentor"),
            "Admin": _t("logbook.role_admin", "Admin"),
        }[v],
    )

    if logbook_view == "Trainee":
        lcol1, lcol2 = st.columns(2)
        with lcol1:
            lb_name = st.text_input(_t("common.your_name", "Your name"), key="lb_trainee_name")
        with lcol2:
            lb_role = st.selectbox(_t("common.your_role", "Your role"),
                                    ["ttc_trainee", "jss_intern"], key="lb_trainee_role")
        if st.button(_t("logbook.view_my_logbook", "View my logbook"), key="lb_trainee_go") and lb_name:
            with _cursor() as cur:
                st.session_state["lb_trainee_id"] = get_or_create_teacher(cur, lb_name, role=lb_role)

        lb_trainee_id = st.session_state.get("lb_trainee_id")
        if lb_trainee_id is None:
            st.info(_t("logbook.enter_name_role", "Enter your name and role above to view your logbook."))
        else:
            with st.expander(_t("logbook.add_general_note_expander", "Add a general note")):
                note_title = st.text_input(_t("logbook.title_label", "Title"), key="lb_note_title")
                note_text = st.text_area(_t("logbook.note_label", "Note"), key="lb_note_text")
                if st.button(_t("logbook.add_note_button", "Add note"), key="lb_note_add") and note_title and note_text:
                    with _cursor() as cur:
                        _record_input_signal_if_first_entry(cur, lb_trainee_id)
                        entry_id = create_logbook_entry(
                            cur, trainee_id=lb_trainee_id, entry_type="general_note", title=note_title,
                        )
                        # No body column on practicum_logbook_entries for a general note -- its text is
                        # stored as the entry's first comment instead (see practicum_store.py docstring).
                        add_comment(cur, entry_id, lb_trainee_id, note_text)
                    st.success(_t("logbook.note_added", "Note added."))
                    st.rerun()

            with st.expander(_t("logbook.report_blocker_expander",
                    "Report a blocker (class size, missing resources, workload, etc.)")):
                st.caption(_t("logbook.report_blocker_caption",
                    "Holton/CIPP Process signal: anything getting in the way of applying what you've "
                    "learned. This is separate from a logbook entry -- it isn't reviewed or actioned "
                    "like one, but mentors and programme admins can see it (under Reported Blockers / "
                    "Blocker Insights) so patterns across trainees can be seen and followed up on."
                ))
                # st.form(..., clear_on_submit=True) instead of loose widgets +
                # manual del/session_state surgery -- deleting a widget's
                # session_state key by hand (what this used to do) turned out
                # not to reliably clear a multiselect in practice. A form is
                # Streamlit's own built-in mechanism for "reset these inputs
                # on submit", so it's what's actually reliable here.
                with st.form("lb_blocker_form", clear_on_submit=True):
                    # Category VALUES left untranslated deliberately -- see
                    # strings.py's module docstring (stored + aggregated on
                    # Blocker Insights, so translating them would fragment
                    # the chart by whichever language was active at submit
                    # time).
                    blocker_categories = st.multiselect(
                        _t("logbook.category_optional", "Category (optional)"),
                        ["Class size", "Missing resources", "Workload", "Scheduling/time", "Other"],
                        key="lb_blocker_categories",
                    )
                    blocker_text = st.text_area(_t("logbook.blocker_text_label", "What's getting in the way?"),
                                                 key="lb_blocker_text")
                    blocker_submitted = st.form_submit_button(_t("logbook.report_blocker_button", "Report blocker"))

                if blocker_submitted and blocker_text:
                    try:
                        with _cursor() as cur:
                            record_process_signal(cur, lb_trainee_id, blocker_text, blocker_categories)
                    except Exception as exc:
                        st.warning(
                            _t("logbook.blocker_not_recorded", "Blocker wasn't recorded ({exc}).")
                            .format(exc=type(exc).__name__)
                        )
                    else:
                        # st.toast(), not st.success() -- it's the one message
                        # type Streamlit keeps visible across the st.rerun()
                        # right after it, which a plain success message isn't.
                        st.toast(_t("logbook.blocker_reported_toast", "Blocker reported -- thank you."), icon="✅")
                        st.rerun()

            def _render_trainee_entry(entry: dict) -> None:
                with st.expander(f"[{entry['entry_type']}] {entry['title']} -- {entry['status']}"):
                    st.caption(
                        _t("logbook.submitted_on", "Submitted {date}")
                        .format(date=_format_timestamp(entry["submitted_at"]))
                    )
                    if entry["entry_type"] == "simulation_transcript" and entry["simulation_session_id"]:
                        with _cursor() as cur:
                            session_detail = get_session(cur, entry["simulation_session_id"])
                        with st.expander(_t("common.view_transcript", "View transcript")):
                            _render_simulation_transcript(session_detail)
                    with _cursor() as cur:
                        comments = get_comments(cur, entry["id"])
                    for c in comments:
                        st.markdown(f"**{c['author_name']} ({c['author_role']}):** {c['comment_text']}")
                    reply = st.text_input(_t("common.add_comment", "Add a comment"),
                                           key=f"lb_trainee_reply_{entry['id']}")
                    if st.button(_t("common.post", "Post"), key=f"lb_trainee_post_{entry['id']}") and reply:
                        with _cursor() as cur:
                            add_comment(cur, entry["id"], lb_trainee_id, reply)
                        st.rerun()

            with _cursor() as cur:
                all_entries = get_entries_for_trainee(cur, lb_trainee_id, limit=200)
            # Split by whether a mentor has committed a decision yet -- nothing is ever
            # hidden from the trainee's own record, this is purely for clarity (a long
            # logbook otherwise buries what's still waiting on a reply under what's long
            # since been settled).
            pending_entries = [e for e in all_entries if e["status"] == "submitted"]
            reviewed_entries = [e for e in all_entries if e["status"] != "submitted"]

            st.markdown(f"##### {_t('logbook.pending_review', 'Pending review')}")
            if not pending_entries:
                st.caption(_t("logbook.nothing_pending", "Nothing pending."))
            for entry in pending_entries:
                _render_trainee_entry(entry)

            st.markdown(f"##### {_t('logbook.reviewed', 'Reviewed')}")
            if not reviewed_entries:
                st.caption(_t("logbook.nothing_reviewed_yet", "Nothing reviewed yet."))
            for entry in reviewed_entries:
                _render_trainee_entry(entry)

    elif logbook_view == "Mentor":
        mcol1 = st.columns(1)[0]
        with mcol1:
            mentor_name = st.text_input(_t("common.your_name", "Your name"), key="lb_mentor_name")
        if st.button(_t("logbook.view_my_queue", "View my queue"), key="lb_mentor_go") and mentor_name:
            with _cursor() as cur:
                st.session_state["lb_mentor_id"] = get_or_create_teacher(cur, mentor_name, role="mentor")

        lb_mentor_id = st.session_state.get("lb_mentor_id")
        if lb_mentor_id is None:
            st.info(_t("logbook.enter_name_queue", "Enter your name above to view the review queue."))
        else:
            # Picking up unassigned entries now happens on its own sidebar tab
            # ("Unassigned Submissions") rather than inside this Mentor
            # sub-view -- keeps the thing a mentor checks most often one click
            # away instead of nested two levels deep (Practicum Logbook ->
            # Mentor). That tab asks for the mentor's name separately
            # (lb_unassigned_mentor_id, not lb_mentor_id) so this page stays
            # blank until its own name field is committed here too, rather
            # than inheriting an identity already entered on that other tab.
            st.markdown(f"##### {_t('logbook.assigned_header', 'Your assigned entries (awaiting your review)')}")
            with _cursor() as cur:
                all_assigned = get_entries_for_mentor(cur, mentor_id=lb_mentor_id, limit=200)
            # Only still-pending entries stay in the active queue -- once a decision is
            # committed (reviewed/needs_revision), it moves to "Recent activity" below
            # instead of sitting in this list indefinitely.
            assigned = [e for e in all_assigned if e["status"] == "submitted"]
            committed = sorted(
                (e for e in all_assigned if e["status"] != "submitted"),
                key=lambda e: e["reviewed_at"] or e["submitted_at"], reverse=True,
            )
            if not assigned:
                st.caption(_t("logbook.nothing_assigned", "Nothing assigned to you yet."))
            for entry in assigned:
                with st.expander(
                    f"[{entry['entry_type']}] {entry['title']} -- {entry['trainee_name']} "
                    f"({entry['trainee_role']}) -- {entry['status']} -- "
                    + _t("logbook.submitted_on", "submitted {date}")
                      .format(date=_format_timestamp(entry["submitted_at"]))
                ):
                    if entry["entry_type"] == "simulation_transcript" and entry["simulation_session_id"]:
                        with _cursor() as cur:
                            session_detail = get_session(cur, entry["simulation_session_id"])
                        with st.expander(_t("common.view_transcript", "View transcript")):
                            _render_simulation_transcript(session_detail)
                    with _cursor() as cur:
                        comments = get_comments(cur, entry["id"])
                    for c in comments:
                        st.markdown(f"**{c['author_name']} ({c['author_role']}):** {c['comment_text']}")
                    mentor_reply = st.text_input(_t("common.add_comment", "Add a comment"),
                                                  key=f"lb_mentor_reply_{entry['id']}")
                    if st.button(_t("common.post", "Post"), key=f"lb_mentor_post_{entry['id']}") and mentor_reply:
                        with _cursor() as cur:
                            add_comment(cur, entry["id"], lb_mentor_id, mentor_reply)
                        st.rerun()
                    scol1, scol2 = st.columns(2)
                    with scol1:
                        if st.button(_t("logbook.mark_reviewed", "Mark reviewed"), key=f"lb_reviewed_{entry['id']}"):
                            with _cursor() as cur:
                                set_entry_status(cur, entry["id"], "reviewed")
                                # Holton/CIPP Context signal: this mentor review IS the
                                # supervisor check-in this dimension tracks (see
                                # app/evaluation/telemetry.py's docstring). Wrapped
                                # separately so a telemetry hiccup never blocks or
                                # undoes the review itself -- the review already
                                # committed above by the time this runs.
                                try:
                                    record_context_signal(cur, entry["id"], "reviewed")
                                except Exception as exc:
                                    st.warning(
                                        _t("logbook.review_signal_warning",
                                           "Review saved, but the evaluation signal wasn't recorded "
                                           "({exc}). Not a problem for the review itself.")
                                        .format(exc=type(exc).__name__)
                                    )
                            st.rerun()
                    with scol2:
                        if st.button(_t("logbook.needs_revision", "Needs revision"), key=f"lb_revision_{entry['id']}"):
                            with _cursor() as cur:
                                set_entry_status(cur, entry["id"], "needs_revision")
                                try:
                                    record_context_signal(cur, entry["id"], "needs_revision")
                                except Exception as exc:
                                    st.warning(
                                        _t("logbook.review_signal_warning",
                                           "Review saved, but the evaluation signal wasn't recorded "
                                           "({exc}). Not a problem for the review itself.")
                                        .format(exc=type(exc).__name__)
                                    )
                            st.rerun()

            st.markdown(f"##### {_t('logbook.recent_activity_header', 'Recent activity (your last 10 committed reviews)')}")
            st.caption(_t("logbook.recent_activity_caption",
                "Read-only history -- once you've marked an entry reviewed or needs-revision, it moves "
                "here instead of staying in the active queue above. Nothing is deleted; the full record "
                "stays available under Admin."
            ))
            if not committed:
                st.caption(_t("logbook.nothing_reviewed_yet", "Nothing reviewed yet."))
            for entry in committed[:10]:
                st.write(
                    f"- [{entry['entry_type']}] {entry['title']} -- {entry['trainee_name']} "
                    f"({entry['trainee_role']}) -- **{entry['status']}** -- "
                    f"{_format_timestamp(entry['reviewed_at'] or entry['submitted_at'])}"
                )

    elif logbook_view == "Admin":
        admin_name = st.text_input(_t("common.your_name", "Your name"), key="lb_admin_name")
        if st.button(_t("logbook.view_audit_log_button", "View full audit log"), key="lb_admin_go") and admin_name:
            with _cursor() as cur:
                st.session_state["lb_admin_id"] = get_or_create_teacher(cur, admin_name, role="admin")

        if st.session_state.get("lb_admin_id") is None:
            st.info(_t("logbook.enter_name_audit", "Enter your name above to view the full practicum log."))
        else:
            st.caption(_t("logbook.admin_caption",
                "Full, unfiltered view across every trainee and mentor -- for programme oversight, not "
                "day-to-day review. Mentors see their own last 10 committed reviews above instead; this "
                "is the complete record behind that."
            ))
            with _cursor() as cur:
                everything = get_entries_for_mentor(cur, mentor_id=None, limit=200)
            admin_pending = [e for e in everything if e["status"] == "submitted"]
            admin_committed = sorted(
                (e for e in everything if e["status"] != "submitted"),
                key=lambda e: e["reviewed_at"] or e["submitted_at"], reverse=True,
            )

            st.markdown(f"##### {_t('logbook.all_pending_header', 'All pending ({count})').format(count=len(admin_pending))}")
            if not admin_pending:
                st.caption(_t("logbook.nothing_pending_programme", "Nothing pending across the programme."))
            for entry in admin_pending:
                st.write(
                    f"- [{entry['entry_type']}] {entry['title']} -- {entry['trainee_name']} "
                    f"({entry['trainee_role']}) -- "
                    + _t("logbook.submitted_on", "submitted {date}")
                      .format(date=_format_timestamp(entry["submitted_at"]))
                )

            st.markdown(f"##### {_t('logbook.all_committed_header', 'All committed ({count})').format(count=len(admin_committed))}")
            if not admin_committed:
                st.caption(_t("logbook.nothing_committed_programme", "Nothing committed across the programme yet."))
            for entry in admin_committed:
                st.write(
                    f"- [{entry['entry_type']}] {entry['title']} -- {entry['trainee_name']} "
                    f"({entry['trainee_role']}) -- **{entry['status']}** -- "
                    f"{_format_timestamp(entry['reviewed_at'] or entry['submitted_at'])}"
                )

if selected == "Document Intake":
    st.subheader(_t("intake.subheader", "Document Intake"))
    st.caption(_t("intake.caption",
        "Upload a new knowledge source. An agent checks whether it has a real text layer and, if "
        "so, proposes which ingestion pipeline it matches -- nothing is written to the database "
        "until you confirm (or correct) that proposal. A scanned document, or one the agent can't "
        "place, lands in 'Needs review' instead of being guessed at."
    ))

    with st.form("intake_upload_form", clear_on_submit=True):
        uploaded = st.file_uploader(_t("intake.upload_label", "PDF to ingest"), type=["pdf"])
        description = st.text_area(
            _t("intake.description_label", "What is this document?"),
            placeholder=_t("intake.description_placeholder",
                           'e.g. "CUE Universities General Regulations, 2026 draft"'),
        )
        submitted = st.form_submit_button(_t("intake.submit", "Upload and classify"))

    if submitted:
        if not uploaded:
            st.warning(_t("intake.no_file", "Choose a PDF first."))
        elif not description.strip():
            st.warning(_t("intake.no_description", "Add a short description first."))
        else:
            with st.spinner(_t("intake.classifying", "Reading the document and checking what it is...")):
                try:
                    stored_path = save_upload(uploaded.getvalue(), uploaded.name)
                    classification = classify_document(_get_gateway(), stored_path, description.strip())
                    with _cursor() as cur:
                        create_intake_record(
                            cur, original_filename=uploaded.name, stored_path=stored_path,
                            description=description.strip(), classification=classification,
                        )
                except Exception as exc:
                    _friendly_gateway_error(exc)
                else:
                    st.success(_t("intake.uploaded", "Uploaded and classified -- see below."))
                    st.rerun()

    st.divider()

    with _cursor() as cur:
        ready = list_intake(cur, statuses=["ready"])
        needs_review = list_intake(cur, statuses=["pending_review"])
        manual = list_intake(cur, statuses=["approved_manual"])
        history = list_intake(cur, statuses=["ingested", "rejected"])

    _INTAKE_FLAG_LABELS = {
        "ocr_needed": _t("intake.flag_ocr", "Scanned document -- no readable text layer"),
        "unrecognized": _t("intake.flag_unrecognized", "Doesn't match a known document type"),
        "low_confidence": _t("intake.flag_low_confidence", "Matched a type, but not confidently"),
        "new_legal_instrument": _t("intake.flag_new_instrument",
                                    "New legal/regulatory instrument -- needs a dedicated parser "
                                    "built by hand before it can be ingested"),
    }

    st.markdown(f"##### {_t('intake.ready_header', 'Ready to ingest ({count})').format(count=len(ready))}")
    if not ready:
        st.caption(_t("intake.ready_none", "Nothing waiting for confirmation."))
    for rec in ready:
        with st.container(border=True):
            st.markdown(f"**{rec['original_filename']}** &mdash; *{rec['detected_family']}*")
            st.caption(rec["description"])
            if rec["agent_reasoning"]:
                st.caption(f"Agent: {rec['agent_reasoning']}")
            meta = rec["detected_metadata"] or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            col1, col2 = st.columns(2)
            learning_area = col1.text_input(
                _t("intake.learning_area", "Learning area / subject"),
                value=meta.get("learning_area", ""), key=f"intake_la_{rec['id']}",
            )
            grade = col2.text_input(
                _t("intake.grade", "Grade"),
                value=str(meta.get("grade", "")), key=f"intake_grade_{rec['id']}",
            )
            if st.button(_t("intake.confirm_ingest", "Confirm & ingest"), key=f"intake_go_{rec['id']}"):
                new_meta = {"learning_area": learning_area, "grade": grade}
                with _cursor() as cur:
                    update_metadata(cur, rec["id"], new_meta)
                rec["detected_metadata"] = new_meta

                # Live progress window: each line the real script prints shows up here
                # as it happens, rather than a spinner with no visibility until the end.
                run_result: dict = {}
                output_lines: list[str] = []
                with st.status(
                    _t("intake.ingesting", "Running the ingestion script..."), expanded=True
                ) as status_box:
                    for line in stream_known_ingestion(rec, run_result):
                        output_lines.append(line)
                        status_box.write(line)
                    ok = run_result.get("returncode") == 0
                    status_box.update(
                        label=_t("intake.ingest_success", "Ingested.") if ok
                              else _t("intake.ingest_failed", "The ingestion script failed."),
                        state="complete" if ok else "error",
                    )

                full_output = "\n".join(output_lines)
                if ok:
                    with _cursor() as cur:
                        mark_ingested(cur, rec["id"], {"stdout": full_output[-4000:]})
                    st.success(_t("intake.ingest_success", "Ingested."))
                else:
                    st.error(_t("intake.ingest_failed", "The ingestion script failed -- see output above."))
                st.rerun()

    st.markdown(f"##### {_t('intake.review_header', 'Needs review ({count})').format(count=len(needs_review))}")
    if not needs_review:
        st.caption(_t("intake.review_none", "Nothing flagged."))
    for rec in needs_review:
        with st.container(border=True):
            st.markdown(f"**{rec['original_filename']}**")
            st.caption(rec["description"])
            st.warning(_INTAKE_FLAG_LABELS.get(rec["flag_reason"], rec["flag_reason"] or ""))
            if rec["agent_reasoning"]:
                st.caption(f"Agent: {rec['agent_reasoning']}")
            c1, c2 = st.columns(2)
            if c1.button(_t("intake.approve_manual", "Approve (needs manual build)"),
                          key=f"intake_approve_{rec['id']}"):
                with _cursor() as cur:
                    set_status(cur, rec["id"], "approved_manual")
                st.rerun()
            if c2.button(_t("intake.reject", "Reject"), key=f"intake_reject_{rec['id']}"):
                with _cursor() as cur:
                    set_status(cur, rec["id"], "rejected")
                st.rerun()

    if manual:
        st.markdown(
            f"##### {_t('intake.manual_header', 'Approved, awaiting manual build ({count})').format(count=len(manual))}"
        )
        for rec in manual:
            with st.container(border=True):
                st.markdown(f"**{rec['original_filename']}**")
                st.caption(rec["description"])
                st.caption(_INTAKE_FLAG_LABELS.get(rec["flag_reason"], rec["flag_reason"] or ""))

    if history:
        with st.expander(_t("intake.history_header", "History")):
            for rec in history:
                st.write(f"- [{rec['status']}] {rec['original_filename']} &mdash; {rec['description']}")
