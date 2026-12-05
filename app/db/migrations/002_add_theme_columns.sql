-- Adds the "Theme" grouping level discovered by inspecting a real KICD
-- curriculum design PDF (Grade 7 English, Dec 2026): a page heading like
-- "THEME 1.0: PERSONAL RESPONSIBILITY" groups several Strands together.
--
-- It carries no competencies, values, KIQs or code of its own that a lesson
-- plan would ever cite directly -- it's a thematic label, not a separately
-- numbered KICD unit. So rather than add a 5th node_type (which would mean
-- touching the node_type CHECK constraint and the tree-walking logic), it's
-- denormalized onto the strand and sub_strand nodes it groups, the same way
-- grade_level and learning_area_name already are.
--
-- Run this after 001_initial_schema.sql, the same way: e.g.
--   sudo -u postgres psql -d kenya_cbc < ~/kenya_cbc_copilot/app/db/migrations/002_add_theme_columns.sql

ALTER TABLE curriculum_hierarchy ADD COLUMN IF NOT EXISTS theme_code  TEXT;
ALTER TABLE curriculum_hierarchy ADD COLUMN IF NOT EXISTS theme_title TEXT;
