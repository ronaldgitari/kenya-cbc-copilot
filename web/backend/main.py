"""FastAPI backend for the custom React site -- wraps the SAME Python
modules the Streamlit app uses (app.authoring.*, app.retrieval.*,
app.evaluation.*), against the SAME Neon database. Streamlit keeps running
unmodified and unaffected; this is a second, independent frontend's backend,
not a replacement.

No new tables, no schema changes -- every endpoint here is a thin HTTP
wrapper around functions that already exist and are already used by
streamlit_app.py. Run with:

    uvicorn web.backend.main:app --reload --port 8000

CORS always allows the local Vite dev ports; add the deployed frontend's
real origin(s) via the ALLOWED_ORIGINS env var (comma-separated) rather
than editing this file.
"""
import os
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.authoring.training_simulator import (
    get_assignment_transcript,
    get_or_start_question,
    list_assigned_scenarios,
    submit_answer,
)
from app.config import load_config
from app.evaluation.telemetry import get_reported_blockers
from app.gateway.model_gateway import ModelGateway
from app.storage.plan_store import get_or_create_teacher
from app.storage.practicum_store import get_entries_for_trainee

app = FastAPI(title="Baptista API", version="0.1.0")

# Allowed origins come from the ALLOWED_ORIGINS env var (comma-separated),
# e.g. "https://baptista.vercel.app,https://baptista-git-web-custom-site.vercel.app"
# so the deployed Vercel URL(s) can be added without touching this file.
# The two local Vite dev ports are always included so local development
# keeps working regardless of what's set in production.
_extra_origins = [
    origin.strip()
    for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", *_extra_origins],
    allow_methods=["*"],
    allow_headers=["*"],
)


# -- connection/gateway plumbing -------------------------------------------
# Same lazy-singleton pattern streamlit_app.py uses (@st.cache_resource),
# just without Streamlit's own caching decorator available here.
_connection = None
_gateway = None


def _get_connection():
    global _connection
    if _connection is None:
        import psycopg
        config = load_config()
        _connection = psycopg.connect(config.db.dsn, autocommit=True)
    return _connection


def _get_gateway() -> ModelGateway:
    global _gateway
    if _gateway is None:
        config = load_config()
        _gateway = ModelGateway(config.gateway)
    return _gateway


@contextmanager
def _cursor():
    conn = _get_connection()
    cur = conn.cursor()
    try:
        yield cur
    finally:
        cur.close()


# -- schemas (camelCase, matching src/api/client.ts exactly) ---------------

UserRole = Literal["ttc_trainee", "mentor", "trainer"]
Language = Literal["EN", "SW"]


class SessionUser(BaseModel):
    id: str
    name: str
    role: UserRole
    institution: str = "Teacher Training College"
    language: Language = "EN"


class SessionCreateRequest(BaseModel):
    name: str
    role: UserRole


class TrainingScenarioSummary(BaseModel):
    id: str
    title: str
    description: str
    dueDate: str
    daysLeft: Optional[int] = None
    status: Literal["in_progress", "completed", "not_started"]
    currentQuestion: Optional[int] = None
    totalQuestions: int
    mentorFeedback: Optional[str] = None


class DashboardResponse(BaseModel):
    scenarios: list[TrainingScenarioSummary]
    practicumEntryCount: int
    blockerCount: int


class CitationOut(BaseModel):
    code: str


class SimulatorFeedback(BaseModel):
    verdict: Literal["correct", "partly_correct", "needs_revision"]
    body: str
    citation: str


class SimulatorQuestion(BaseModel):
    id: str
    index: int
    total: int
    objective: str
    prompt: str
    regulationRef: str
    userAnswer: Optional[str] = None
    feedback: Optional[SimulatorFeedback] = None


class ScenarioDetailResponse(BaseModel):
    assignmentId: str
    title: str
    description: str
    status: str
    questions: list[SimulatorQuestion]


class AnswerRequest(BaseModel):
    answer: str


class BlockerEntryOut(BaseModel):
    id: str
    traineeName: str
    role: UserRole
    categories: list[str]
    timestamp: str
    description: str


# -- helpers ----------------------------------------------------------------

def _map_status(db_status: str) -> str:
    return {"pending": "not_started", "in_progress": "in_progress", "completed": "completed"}.get(
        db_status, "not_started"
    )


def _days_left(due_date: date | None) -> Optional[int]:
    if due_date is None:
        return None
    return (due_date - date.today()).days


# -- routes -------------------------------------------------------------

@app.post("/api/v1/session", response_model=SessionUser)
def create_session(body: SessionCreateRequest):
    with _cursor() as cur:
        user_id = get_or_create_teacher(cur, body.name, role=body.role)
    return SessionUser(id=user_id, name=body.name.strip(), role=body.role)


@app.get("/api/v1/dashboard", response_model=DashboardResponse)
def dashboard(user: str):
    """`user` is a users.id (uuid string) -- the frontend calls /session
    first to resolve a typed name into one, same as the Session Card does
    in the Streamlit app."""
    with _cursor() as cur:
        assigned = list_assigned_scenarios(cur, user)
        entries = get_entries_for_trainee(cur, user, limit=100)
        blockers = get_reported_blockers(cur, limit=500)

    scenarios = []
    for a in assigned:
        current_question = None
        if a["status"] == "in_progress":
            with _cursor() as cur:
                transcript = get_assignment_transcript(cur, a["assignment_id"])
            answered = sum(1 for r in transcript["responses"] if r.get("trainee_answer") is not None)
            current_question = min(answered + 1, a["num_questions"])
        scenarios.append(TrainingScenarioSummary(
            id=a["assignment_id"],
            title=a["title"],
            description=a["description"],
            dueDate=str(a["due_date"]),
            daysLeft=_days_left(a["due_date"]),
            status=_map_status(a["status"]),
            currentQuestion=current_question,
            totalQuestions=a["num_questions"],
        ))

    return DashboardResponse(
        scenarios=scenarios,
        practicumEntryCount=len(entries),
        blockerCount=len([b for b in blockers]),
    )


@app.get("/api/v1/scenarios/{assignment_id}", response_model=ScenarioDetailResponse)
def get_scenario(assignment_id: str):
    try:
        with _cursor() as cur:
            transcript = get_assignment_transcript(cur, assignment_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    questions: list[SimulatorQuestion] = []
    for r in transcript["responses"]:
        feedback = None
        if r.get("feedback_text"):
            feedback = SimulatorFeedback(
                verdict="correct" if r.get("feedback_grounded") else "needs_revision",
                body=r["feedback_text"],
                citation=", ".join(c.get("code", c) if isinstance(c, dict) else c
                                    for c in (r.get("feedback_citations") or [])),
            )
        questions.append(SimulatorQuestion(
            id=f"{assignment_id}-{r['question_number']}",
            index=r["question_number"],
            total=transcript["num_questions"],
            objective=transcript["description"],
            prompt=r["question_text"],
            regulationRef=", ".join(c.get("code", c) if isinstance(c, dict) else c
                                     for c in (r.get("question_citations") or [])),
            userAnswer=r.get("trainee_answer"),
            feedback=feedback,
        ))

    # If the assignment isn't completed and there's no open unanswered
    # question yet, generate one now (same lazy-generation the Streamlit
    # "Start / continue" button triggers) so the frontend always has
    # something to show.
    if transcript["status"] != "completed" and (
        not questions or questions[-1].userAnswer is not None
    ):
        try:
            with _cursor() as cur:
                q = get_or_start_question(cur, _get_gateway(), assignment_id, language="en")
            questions.append(SimulatorQuestion(
                id=f"{assignment_id}-{q.question_number}",
                index=q.question_number,
                total=q.total_questions,
                objective=transcript["description"],
                prompt=q.question_text,
                regulationRef=", ".join(q.citations),
            ))
        except Exception:
            pass  # leave the list as-is; frontend shows what it has

    return ScenarioDetailResponse(
        assignmentId=assignment_id,
        title=transcript["title"],
        description=transcript["description"],
        status=transcript["status"],
        questions=questions,
    )


@app.post("/api/v1/scenarios/{assignment_id}/questions/{question_id}/answer")
def answer_scenario_question(assignment_id: str, question_id: str, body: AnswerRequest):
    try:
        with _cursor() as cur:
            result = submit_answer(cur, _get_gateway(), assignment_id, body.answer, language="en")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not generate feedback: {exc}")
    return {
        "feedbackText": result.feedback_text,
        "citations": result.citations,
        "grounded": result.grounded,
        "completed": result.completed,
    }


@app.get("/api/v1/blockers", response_model=list[BlockerEntryOut])
def blockers(q: str = ""):
    with _cursor() as cur:
        rows = get_reported_blockers(cur, limit=500)
    out = [
        BlockerEntryOut(
            id=b["id"], traineeName=b["trainee_name"], role=b["trainee_role"],
            categories=b["categories"], timestamp=str(b["recorded_at"]), description=b["text"],
        )
        for b in rows
    ]
    if q:
        ql = q.lower()
        out = [b for b in out if ql in (b.traineeName + " " + b.description).lower()]
    return out


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
