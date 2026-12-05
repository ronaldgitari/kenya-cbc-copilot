-- sba_rubric_mark_bands had NO duplicate-protection at all (unlike
-- sba_rubric_criteria, which already has a UNIQUE constraint on `code`
-- backing its `ON CONFLICT (code) DO NOTHING`), and sba_rubric_sets had
-- none either -- see load_sba_to_db.py's _get_or_create_rubric_set() for
-- the sets-level fix (an application-level lookup-before-insert, no DB
-- constraint needed there, same pattern already used for
-- curriculum_hierarchy nodes).
--
-- Found 2026-12-03: re-running load_sba_to_db.py on the same document
-- (which happened repeatedly while iterating on sba_parser.py this
-- session) created a brand-new sba_rubric_sets row every time, and a
-- brand-new set of sba_rubric_mark_bands rows attached to it every time
-- -- real, confirmed duplication (English Grade 8, Task 1: mark-band
-- count climbed 0 -> 4 -> 4 -> 4 across four same-day runs), not a
-- hypothetical.
--
-- A mark band's natural key is (rubric_set_id, level) -- one set
-- shouldn't have two different mark ranges for the same level.
-- COALESCE(level, -1) handles the rare case where a row's level couldn't
-- be parsed (level is nullable on this table), since NULL <> NULL would
-- otherwise let duplicate NULL-level rows slip through a plain UNIQUE
-- constraint.

CREATE UNIQUE INDEX IF NOT EXISTS sba_rubric_mark_bands_unique
    ON sba_rubric_mark_bands (rubric_set_id, (COALESCE(level, -1)));
