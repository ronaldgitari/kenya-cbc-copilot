-- Evaluation telemetry (MVP Plan section 6: Kraiger now, Holton/CIPP deferred).
--
-- One row per lesson_plans row (lesson_plan_id is UNIQUE, not just indexed),
-- filled in incrementally: cognitive_score/skill_score are computed
-- automatically from the plan's own content at generation/save time or on a
-- later backfill; affective_confidence is only ever set when a teacher
-- actually provides it, so it's NULL for every plan until that happens --
-- that's the correct default state, not a missing-data bug.
--
-- holton_cipp_data is a single reserved JSONB column, deliberately with no
-- fixed shape yet: those dimensions (context, pre-deployment readiness,
-- environmental transfer blockers) need data from the TIMEC/TPAD modules
-- that doesn't exist yet, and the MVP Plan is explicit that this table
-- should take them later without a schema rewrite. Committing to named
-- columns now would mean guessing a shape nothing has designed yet.

CREATE TABLE IF NOT EXISTS evaluation_telemetry (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_plan_id           UUID NOT NULL UNIQUE REFERENCES lesson_plans(id) ON DELETE CASCADE,

    -- Kraiger, Ford & Salas -- built now, see app/evaluation/telemetry.py
    cognitive_score          NUMERIC,                 -- fraction of cited CBC/SBA codes that verify (0.0-1.0)
    cognitive_codes_cited    INTEGER,
    cognitive_codes_verified INTEGER,

    skill_score              NUMERIC,                 -- structural-completeness heuristic (0.0-1.0)
    skill_elements_present   TEXT[],
    skill_elements_missing   TEXT[],

    affective_confidence     SMALLINT CHECK (affective_confidence BETWEEN 1 AND 5),
    affective_comment        TEXT,

    -- Holton HRD / Stufflebeam CIPP -- deferred, reserved only (see above)
    holton_cipp_data         JSONB,

    computed_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_evaluation_telemetry_plan ON evaluation_telemetry(lesson_plan_id);
