"""Seeds a small starter library of classroom roleplay scenarios into
simulation_scenarios (app/db/migrations/007_module4_practicum_hub.sql).

NOT AN OFFICIAL SOURCE: unlike every other ingestion script in this project
(load_governance_to_db.py, load_tpad_standards.py), this content is NOT
transcribed from a TSC/TTC/KICD document -- the user confirmed (2026-12-04)
there is no fixed practicum assessment rubric or scenario bank to build
from. These 8 scenarios (2 per category named in the project handoff doc's
Module 4 feature list) are illustrative starter prompts Claude wrote for
this build, meant to give the roleplay simulator something to offer a
trainee on day one. Every row is written with is_illustrative=true (the
column's own default) precisely so nothing downstream can mistake this for
a sourced, official scenario bank. Add real ones (or replace these) freely --
nothing else in the schema or code assumes these specific rows exist.

IDEMPOTENCY: upserts by (category, title) -- no natural external code here
(unlike citation_code elsewhere in this project), so this is an
application-level key rather than a DB UNIQUE constraint.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# (category, title, scenario_setup, character_brief)
_SCENARIOS = [
    (
        "classroom_management",
        "A noisy class after break",
        "You return from break to find your Grade 7 Mathematics class very noisy, with several learners out of "
        "their seats arguing over a dropped item.",
        "You are playing Brian, a confident 13-year-old who is the loudest voice in the group. He challenges the "
        "teacher's attempt to restore order with jokes and mild defiance, but is not fundamentally hostile -- he "
        "responds to a teacher who is calm and fair, and loses interest in acting up if not given an audience.",
    ),
    (
        "classroom_management",
        "Lesson interrupted by a technical failure",
        "Midway through a Grade 8 Integrated Science lesson using a projector, the power goes off and the class "
        "starts getting restless.",
        "You are playing Faith, a conscientious learner who tries to help restore calm but voices frustration "
        "about lost learning time and asks the teacher pointed questions about what happens next.",
    ),
    (
        "learner_discipline",
        "Repeated late homework submission",
        "A Grade 9 learner, Peter, has not submitted homework for the third week running.",
        "You are playing Peter. He is embarrassed and initially gives vague excuses ('I forgot', 'I was busy'), "
        "but opens up if asked calm, specific, non-accusatory questions, eventually revealing he's been helping "
        "care for a younger sibling at home in the evenings.",
    ),
    (
        "learner_discipline",
        "Learner caught looking at a neighbour's paper during a CAT",
        "During a Continuous Assessment Test, you notice a Grade 7 learner, Ann, glancing repeatedly at a "
        "neighbour's paper.",
        "You are playing Ann. She is nervous and initially denies it, but is not aggressive or defiant -- she "
        "responds to calm, fair, private questioning rather than being confronted in front of the class.",
    ),
    (
        "special_needs_inclusion",
        "Learner with a hearing difficulty seated at the back",
        "You notice a Grade 8 learner, Daniel, who has a mild hearing impairment, struggling to follow "
        "instructions from the back of the classroom.",
        "You are playing Daniel. He is a bit withdrawn about his hearing difficulty and hesitant to ask the "
        "teacher to repeat things in front of classmates, but responds well and opens up if the teacher checks "
        "in with him privately and kindly, away from the rest of the class.",
    ),
    (
        "special_needs_inclusion",
        "Learner with dyslexia anxious about reading aloud",
        "A Grade 7 learner, Mercy, who has been assessed with dyslexia, becomes visibly anxious whenever asked "
        "to read aloud in English class.",
        "You are playing Mercy. She is anxious and tries to avoid reading aloud (asking to go to the toilet, "
        "saying she doesn't feel well), but visibly relaxes and engages if the teacher offers her an alternative "
        "way to participate rather than insisting she read aloud.",
    ),
    (
        "parent_teacher",
        "Parent concerned about a dropping exam score",
        "A parent arrives at school unannounced, concerned that their child's exam score has dropped sharply "
        "this term.",
        "You are playing Mrs. Otieno, the parent. You are worried and a little frustrated, and want concrete "
        "answers about what's going on and what the school will do -- but you are reasonable and de-escalate if "
        "the teacher listens genuinely and offers something specific, rather than vague reassurance.",
    ),
    (
        "parent_teacher",
        "Parent disputes a disciplinary note sent home",
        "A parent arrives upset after receiving a note home saying their child was involved in a playground "
        "fight.",
        "You are playing Mr. Kamau, the parent. You are defensive of your child at first and skeptical of the "
        "school's version of events, but become willing to engage constructively once you feel heard and are "
        "given specific details rather than generalities.",
    ),
]


def _upsert_scenario(cur, category: str, title: str, scenario_setup: str, character_brief: str) -> str:
    cur.execute(
        "SELECT id FROM simulation_scenarios WHERE category = %s AND title = %s",
        (category, title),
    )
    row = cur.fetchone()
    if row:
        scenario_id = row[0]
        cur.execute(
            "UPDATE simulation_scenarios SET scenario_setup = %s, character_brief = %s, is_illustrative = true "
            "WHERE id = %s",
            (scenario_setup, character_brief, scenario_id),
        )
        return scenario_id

    cur.execute(
        """
        INSERT INTO simulation_scenarios (category, title, scenario_setup, character_brief, is_illustrative)
        VALUES (%s, %s, %s, %s, true)
        RETURNING id
        """,
        (category, title, scenario_setup, character_brief),
    )
    return cur.fetchone()[0]


def load_practicum_scenarios(cur) -> dict:
    loaded = 0
    for category, title, scenario_setup, character_brief in _SCENARIOS:
        _upsert_scenario(cur, category, title, scenario_setup, character_brief)
        loaded += 1
    return {"scenarios_loaded": loaded}


if __name__ == "__main__":
    import psycopg

    from app.config import load_config

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            summary = load_practicum_scenarios(cur)

    print(f"Scenarios loaded/updated: {summary['scenarios_loaded']}")
    print("Verify with:")
    print("  SELECT category, title, is_illustrative FROM simulation_scenarios ORDER BY category, title;")
