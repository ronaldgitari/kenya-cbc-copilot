# Kenya CBC Lesson & SBA Co-Pilot (Module 2) -- build scaffold

## First-time setup

1. `python -m venv .venv && .venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (WSL2/Linux)
2. `pip install -r requirements.txt`
3. `copy .env.example .env` (Windows) or `cp .env.example .env` (WSL2/Linux)
4. Open `.env` and fill in:
   - `OPENAI_API_KEY` -- your GPT-6 API key. Never commit this file; it's in `.gitignore` already.
   - `POSTGRES_DSN` -- point this at the T20's Postgres + pgvector instance (the one the benchmark ran against).
5. Verify the model gateway works: `python scripts/smoke_test_gateway.py`

## Layout

- `app/config.py` -- loads all settings from environment variables. Nothing here is a secret itself.
- `app/gateway/model_gateway.py` -- the one place that calls the GPT-6 API. Add new model-calling features by extending this, not by calling `openai` directly elsewhere.
- `app/ingestion/` -- (next) the KICD/KNEC PDF parsing + chunking + embedding pipeline.
- `app/db/` -- (next) the pgvector schema and query layer, per the MVP Plan doc's §5 sketch.
- `scripts/smoke_test_gateway.py` -- manual sanity check that the key and gateway work end to end.
- `tests/` -- unit tests, to be added alongside each module as it's built.

## Status

Phase 0 scaffold only: config, model gateway, and a smoke test. Next: the `curriculum_hierarchy` table + multi-column PDF parser (MVP Plan doc, open item #5), per the build order in the handoff.
