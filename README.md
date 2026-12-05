# Digital TIMEC & TPAD Companion

An AI-assisted LMS for Kenyan teacher induction, mentorship, and CBC
(Competency-Based Curriculum) pedagogy coaching.

> **A note on this repository's starting point.** This initial commit is a
> snapshot of the project as built up in an AI-assisted chat workflow, not a
> pull from the authoritative, currently-running copy. The real app runs as a
> systemd service on the project owner's own machine, against a Postgres
> database that has had schema and data changes this snapshot may not fully
> reflect (in particular, double-check `app/db/migrations/` against what has
> actually been applied before assuming this repo's migration history is
> complete). Treat this commit as a base to reconcile against the live
> project, not as ground truth on its own.

---

## Why this project exists

Kenya's Teachers Service Commission (TSC) runs two parallel, paperwork-heavy
processes that every serving and trainee teacher has to navigate:

- **TIMEC** -- the induction and mentorship framework for new/trainee
  teachers entering the profession, and
- **TPAD** (Teacher Performance Appraisal and Development) -- the recurring
  self- and supervisor-appraisal cycle every teacher goes through against a
  fixed set of standards and indicators.

Both are built around written rules, checklists, and evidence a teacher has
to interpret and compile largely unassisted, under a curriculum (CBC) that
itself asks for more individualized, competency-based lesson design than
the appraisal paperwork is naturally suited to explain.

This project's bet is narrow and deliberate: an LLM is a good fit for the
*interpretation and coaching* layer around that paperwork -- turning a dense
regulatory document into an answerable question, turning a low
self-assessment score into concrete next steps, giving a trainee a safe
space to rehearse a lesson before a real observation -- **without** ever
being the system of record for what TSC actually requires, or asserting
something is official policy when it isn't. Every module below is built
around that one line: rule-based logic and exact-match citation where
correctness matters, generative coaching only where the point is practical
and judgment-based, and no module may blur the two.

## Architecture

### Shape of the system

A single Streamlit app (`app/ui/streamlit_app.py`) is the only user-facing
surface. It is deliberately thin -- a shell over four independent backend
modules, each with its own data model, its own retrieval/grounding
discipline (or explicit lack of one, when none is needed), and its own
reason for whether and how it calls the model gateway.

```
                         ┌─────────────────────────────┐
                         │   Streamlit UI (one app)     │
                         │   sidebar nav, 3 of 8 panels  │
                         │   visible by default          │
                         └───────────────┬───────────────┘
                                         │
        ┌────────────────┬──────────────┼──────────────┬────────────────┐
        │                │               │               │                │
 Module 1: TIMEC    Module 2: CBC    Module 3: TPAD   Module 4: Practicum
 Governance Copilot  Lesson/SBA       Readiness &      Logbook & Classroom
 (regulatory Q&A)    Co-Pilot         Portfolio Coach  Simulator
        │                │               │                │
        └────────────────┴──────┬────────┴────────────────┘
                                 │
                    ┌────────────┴─────────────┐
                    │   app/gateway/            │
                    │   model_gateway.py         │
                    │   (the ONLY place that     │
                    │   calls the LLM API)        │
                    └────────────┬─────────────┘
                                 │
                    ┌────────────┴─────────────┐
                    │   app/privacy/redact.py    │
                    │   deterministic PII scrub,  │
                    │   applied at this boundary  │
                    │   on every call, before the │
                    │   prompt leaves the process │
                    └───────────────────────────┘

                    ┌───────────────────────────┐
                    │   Postgres + pgvector       │
                    │   one schema, many modules'  │
                    │   tables, append-only         │
                    │   telemetry for evaluation    │
                    └───────────────────────────┘
```

### The four modules

- **Module 1 -- TIMEC Governance Copilot** (`app/authoring/governance_copilot.py`,
  `app/retrieval/governance_retriever.py`, `app/grounding/governance_grounding_gate.py`)
  Answers factual questions against the real TIMEC/TSC regulatory corpus.
  Every claim must trace to an exact-match citation (a real code from the
  ingested document); the grounding gate exists specifically to catch and
  refuse an answer that would otherwise fabricate one. This is the one
  module where correctness-by-citation, not helpfulness, is the design
  priority.

- **Module 2 -- CBC Lesson & SBA Co-Pilot** (`app/authoring/authoring_copilot.py`,
  `app/retrieval/curriculum_retriever.py`, `app/grounding/grounding_gate.py`)
  Helps a teacher draft a CBC-aligned lesson activity or SBA (School-Based
  Assessment) task, grounded in the actual KICD curriculum excerpts
  retrieved for the grade/learning area in question. Same citation
  discipline as Module 1, applied to curriculum content instead of
  regulatory text -- it will refuse to draft something the retrieved
  excerpts don't actually support, rather than invent a plausible-looking
  activity.

- **Module 3 -- TPAD Readiness & Portfolio Coach** (`app/authoring/tpad_coach.py`,
  `app/retrieval/tpad_retriever.py`, `app/export/tpad_portfolio_export.py`)
  Works over a teacher's own self-assessment ratings against TSC's 5
  standards / 25 indicators. Gap-flagging and trend detection are pure
  rule-based arithmetic over the teacher's own numbers -- nothing to
  ground, nothing to cite. Micro-coaching does call the model, but under a
  system prompt that explicitly forbids citing TSC rules or claiming to be
  official guidance: it's generic instructional coaching, scoped to the
  indicator's own wording and the teacher's own evidence notes, never a
  statement of what TSC requires. Portfolio export never touches the model
  at all -- it's a templated document build from the teacher's own stored
  data.

- **Module 4 -- Practicum Logbook & Classroom Simulator** (`app/authoring/classroom_simulator.py`,
  `app/storage/practicum_store.py`)
  A trainee can rehearse a lesson against a simulated class before a real
  observation, log practicum entries, and get mentor review. The logbook
  itself is a straightforward status workflow (submitted -> reviewed /
  needs_revision); the simulator is the one place where the model plays an
  open-ended role (acting as learners/the classroom), so its outputs are
  explicitly framed as rehearsal, not assessment.

### Cross-cutting concerns

- **`app/gateway/model_gateway.py`** is the single chokepoint for every
  model API call across all four modules. No module calls the model
  provider's SDK directly -- this is what makes it possible to apply one
  privacy and reliability discipline everywhere at once, rather than
  per-module.
- **`app/privacy/redact.py`** is a small, deterministic (non-ML,
  regex/heuristic-based) PII scrubber, applied to any free text immediately
  before it reaches `gateway.complete()` -- never to text being stored in
  the database or shown back to a user's own history, since a user should
  always see exactly what they typed in their own records. Deliberately
  not an ML classifier: every real call site in this project passes short,
  structured text, where a lean heuristic pass is enough and a lot easier
  to reason about and test than a model-based approach would be.
- **`app/db/migrations/`** is the one schema, shared by all four modules,
  migrated forward additively (new columns/constraints, not destructive
  rewrites) as each module's needs became concrete -- most visibly in the
  `evaluation_telemetry` table, an append-only, one-row-per-signal log that
  now records data for all of Holton/CIPP's four evaluation dimensions
  (Context, Input, Process, Product) without ever having needed a
  structural rewrite to add the later three.
- **`app/evaluation/telemetry.py`** is the evaluation layer proper --
  Kraiger's four training-evaluation levels (cognitive/skill-based/
  affective outcomes) plus the Holton/Stufflebeam CIPP dimensions
  (Context/Input/Process/Product), recorded as the app is used rather than
  computed after the fact. This is what will eventually let the project
  answer "is this actually working," not just "does the feature run."

## Workflow

### How a request gets built

The working pattern across this whole project, regardless of which module:

1. **Scope the feature down before building it.** Especially for anything
   touching evaluation or schema, the real current database state (current
   migration number, current table shape) is confirmed directly rather
   than assumed, because this repo's working copy and the live database can
   drift out of sync.
2. **Plain-language trade-off explanation before building**, whenever
   there's a real design choice to make (e.g. which of two evaluation
   dimensions needs to exist first because the others depend on it) --
   agreed as a standing preference, not a one-off.
3. **Build, then self-verify before shipping**: a syntax/AST check on every
   edited file, and for anything with real logic, a small test file written
   alongside it (see `app/privacy/test_redact.py` for the pattern: plain
   `unittest`, no external test framework, specifically covering the bugs
   that were actually hit during development, e.g. a redaction
   double-wrapping regression).
4. **Redact at the model boundary, never at storage.** Any new call site
   that sends free text to `gateway.complete()` is expected to pass it
   through `app/privacy/redact.py` first; text going into the database or
   back to the user's own UI never is.

### Local development

```bash
python -m venv .venv && source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env            # fill in OPENAI_API_KEY and POSTGRES_DSN -- never commit this file
python scripts/smoke_test_gateway.py   # confirms the model gateway + key work end to end
```

Apply `app/db/migrations/*.sql` **in numeric order** against your own
Postgres + pgvector instance -- there is no migration runner yet, so this
is currently a manual `psql -f` per file. Several modules also have a
one-off ingestion/load script under `app/ingestion/` (curriculum PDFs,
TIMEC governance transcripts, SBA documents, TPAD standards, practicum
scenarios) that needs to be run once against an empty schema before that
module's retrieval will return anything.

```bash
streamlit run app/ui/streamlit_app.py
```

### Deployment

The live instance runs as a systemd service (`cbc-copilot.service`) on the
project owner's own machine, bound to port 8501. This repository does not
currently include the unit file or deployment scripts for that -- restart
and redeploy are handled manually on the host.

### Status

Actively developed module-by-module rather than against a fixed release
date. TIMEC/TPAD/CBC/Practicum (Modules 1-4) are built and in use; a
deterministic PII-redaction layer sits in front of every model call;
Holton/Stufflebeam CIPP evaluation telemetry (Context, Input, Process,
Product) has been added on top of the original Kraiger-level telemetry.
Bilingual (Kiswahili) support and a mobile-first frontend are planned next,
in that order.
