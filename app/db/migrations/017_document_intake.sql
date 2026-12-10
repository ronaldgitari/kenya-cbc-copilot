-- Document intake queue, for the "upload + agent classifies + human confirms"
-- ingestion flow (added 2026-12-10).
--
-- Every file uploaded through the new "Document Intake" tab gets one row
-- here BEFORE anything is written to the real curriculum/SBA/governance
-- tables. Nothing in those tables is ever touched directly by the upload
-- step -- a row here only leads to a real ingestion once a human has
-- confirmed the agent's classification (status='ready', family known) or
-- approved an unrecognized/scanned document for manual handling
-- (status='approved_manual').
--
-- status lifecycle:
--   pending_review   -> just uploaded, agent has (or hasn't) classified it
--   ready            -> agent matched a known, auto-ingestable family;
--                       waiting on a human to confirm the metadata
--   approved_manual  -> flagged (scanned / unrecognized) but confirmed as
--                       legitimate; needs a human to build/adapt a parser
--                       (same work the CUE regulations needed) -- this is
--                       NOT a signal to auto-parse
--   rejected         -> not wanted; kept only as an audit trail
--   ingested         -> the real ingestion script ran and succeeded
--
-- flag_reason is set whenever the agent could not confidently route the
-- document on its own: 'ocr_needed' (near-zero extractable text -- see
-- app/ingestion/intake_agent.py's text-sample check), 'unrecognized'
-- (text is fine but doesn't match a known family), or 'low_confidence'
-- (matched a family, but the agent itself wasn't sure enough to skip
-- review). NULL means the agent was confident and the document is sitting
-- in the normal 'ready' queue.
--
-- detected_metadata holds whatever the agent proposed (e.g.
-- {"learning_area": "Home Science", "grade": "9"} for curriculum, or
-- {"subject": "...", "grade": "..."} for SBA) -- always human-reviewable/
-- editable in the UI before a 'ready' row is actually ingested.
--
-- ingestion_result holds the real script's reported stats once run (e.g.
-- {"strands_created": 3, "passages_created": 12}), for the record.
CREATE TABLE document_intake (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    original_filename   TEXT NOT NULL,
    stored_path         TEXT NOT NULL,          -- path under uploads_pending/
    description         TEXT NOT NULL,          -- the uploader's own description
    uploaded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),

    status              TEXT NOT NULL DEFAULT 'pending_review'
                        CHECK (status IN ('pending_review', 'ready', 'approved_manual',
                                           'rejected', 'ingested')),

    detected_family     TEXT                    -- 'curriculum' | 'sba' | 'governance' | NULL
                        CHECK (detected_family IN ('curriculum', 'sba', 'governance') OR detected_family IS NULL),
    detected_metadata   JSONB,
    agent_confidence    TEXT CHECK (agent_confidence IN ('high', 'medium', 'low') OR agent_confidence IS NULL),
    agent_reasoning     TEXT,                   -- one-sentence explanation shown to the reviewer

    flag_reason         TEXT CHECK (flag_reason IN ('ocr_needed', 'unrecognized', 'low_confidence',
                                                      'new_legal_instrument') OR flag_reason IS NULL),

    reviewed_at         TIMESTAMPTZ,
    reviewer_note       TEXT,

    ingestion_result    JSONB,
    ingested_at         TIMESTAMPTZ
);

CREATE INDEX document_intake_status_idx ON document_intake (status);
