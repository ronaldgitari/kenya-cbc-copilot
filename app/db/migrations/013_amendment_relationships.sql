-- Migration 005: closes the two schema gaps flagged (not silently worked
-- around) since the 2026 Amendment was first transcribed -- see
-- amend2026_transcript.md's own numbering-scheme note.

-- ---------------------------------------------------------------------------
-- Gap 1: "partial amendment of" relationship, moved from code into data
-- ---------------------------------------------------------------------------
-- Until now, which rows are deltas rather than full restatements of the
-- regulation they touch was tracked as a hand-maintained Python constant,
-- copied in TWO places (governance_grounding_gate.py's
-- _PARTIAL_AMENDMENT_CODES and governance_copilot.py's own copy of the same
-- frozenset) with a comment admitting they had to be "kept in sync by hand".
-- That is exactly the kind of silent-drift risk this project's citation
-- discipline exists to avoid: a fact about how the SOURCE DOCUMENT reads
-- belongs on the row it describes, not duplicated across application files.
ALTER TABLE regulatory_provisions
    ADD COLUMN is_partial_amendment BOOLEAN NOT NULL DEFAULT false;

COMMENT ON COLUMN regulatory_provisions.is_partial_amendment IS
    'True for an amendment-instrument row whose full_text is a short amending '
    'instruction (insert/delete a clause) rather than the complete current '
    'text of the regulation it touches -- e.g. CORT26-R2/R4/R5. Never infer '
    'this from the instrument alone (CORT26-R20 and CORT26-R6/R7 are full '
    'substitutions from the same instrument); set it explicitly per row, '
    'from what the source document actually says.';

UPDATE regulatory_provisions SET is_partial_amendment = true
WHERE citation_code IN ('CORT26-R2', 'CORT26-R4', 'CORT26-R5');

-- ---------------------------------------------------------------------------
-- Gap 2: schedule-level supersession
-- ---------------------------------------------------------------------------
-- CORT26-R6 and CORT26-R7 (the 2026 Amendment's clauses wholesale-replacing
-- the base Code's First and Second Schedules -- see amend2026_transcript.md's
-- "SCHEDULES NOTE") were kept as plain regulation rows for exactly this
-- reason: regulatory_schedules had no status/supersession columns at all, so
-- there was no way to mark the original First/Second Schedule rows as
-- superseded or point them at their replacement. A citation to CORT-SCH1 or
-- CORT-SCH2 could therefore be verified (the row is real) while silently
-- presenting outdated form content as current -- the same failure mode
-- regulatory_provisions.status/superseded_by_provision_id already guards
-- against for regulations, now extended to schedules.
--
-- The replacement text continues to live as a regulation row (CORT26-R6/R7
-- ARE the amendment's own clause numbering, not schedules in their own
-- right -- see amend2026_transcript.md), so the pointer is schedule ->
-- provision, not schedule -> schedule.
ALTER TABLE regulatory_schedules
    ADD COLUMN status TEXT NOT NULL DEFAULT 'in_force'
        CHECK (status IN ('in_force', 'superseded', 'repealed', 'proposed')),
    ADD COLUMN superseded_by_provision_id UUID REFERENCES regulatory_provisions(id),
    ADD COLUMN supersession_note TEXT;

UPDATE regulatory_schedules s
SET status = 'superseded',
    superseded_by_provision_id = p.id,
    supersession_note = 'Content substituted by the 2026 Amendment, clause 6 (' || p.citation_code || ').'
FROM regulatory_provisions p
WHERE s.citation_code = 'CORT-SCH1' AND p.citation_code = 'CORT26-R6';

UPDATE regulatory_schedules s
SET status = 'superseded',
    superseded_by_provision_id = p.id,
    supersession_note = 'Content substituted by the 2026 Amendment, clause 7 (' || p.citation_code || ').'
FROM regulatory_provisions p
WHERE s.citation_code = 'CORT-SCH2' AND p.citation_code = 'CORT26-R7';

-- Sanity check this migration's own backfill actually found both rows (it is
-- silent/no-op if either citation_code doesn't exist yet in this database --
-- e.g. if CORT_AMEND_2026 hasn't been (re-)loaded -- so confirm by hand):
--   SELECT citation_code, status, superseded_by_provision_id, supersession_note
--   FROM regulatory_schedules WHERE citation_code IN ('CORT-SCH1', 'CORT-SCH2');
-- Both rows should show status='superseded' and a non-null superseded_by_provision_id.
