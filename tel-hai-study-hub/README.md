# Tel-Hai Study Hub

A local-first personal study assistant for Psychology and Economics coursework.
It imports materials from your own authenticated Moodle session, keeps them on
your machine, and makes them searchable and questionable through an AI assistant
grounded in your course files.

> **Status: Phase 1 complete** — project scaffolding, configuration, and the local
> SQLite metadata store with its API. Moodle access, document processing,
> indexing, the AI assistant and the dashboard are built in later phases.

## Requirements (macOS)

- Python 3.11+ (`brew install python@3.13`)
- Node.js 20+ (needed from Phase 6)

## Run the backend

```bash
cp .env.example .env          # optional; defaults work out of the box
./scripts/dev-backend.sh      # creates backend/.venv on first run
# API:    http://127.0.0.1:8000/api/health
# Docs:   http://127.0.0.1:8000/docs
```

Data is stored in `./data/` by default (set `TELHAI_DATA_DIR` to move it). The
folder is git-ignored.

## Tests

```bash
cd backend && .venv/bin/pytest -q
```

## Layout

```
backend/app/config.py       settings from environment variables
backend/app/db.py           SQLite connection and versioned migrations
backend/app/repository.py   courses, documents, duplicate detection, sync runs
backend/app/main.py         FastAPI app factory and routes
backend/tests/              migration, repository and API tests
scripts/dev-backend.sh      local development server
```

## Security and privacy

- Academic documents stay on your machine. Nothing is uploaded to an external
  service unless you explicitly authorise it in a later phase.
- Moodle passwords are never requested, stored or logged. Login is done manually
  in a browser window.
- API keys are read from environment variables only and are never written to logs.
- The database and document folders are git-ignored.

## Roadmap

| Phase | Scope | Status |
|------|-------|--------|
| 1 | Scaffolding and local SQLite database | Done |
| 2 | Moodle browser sign-in and course discovery (Playwright) | Next |
| 3 | Document download and organisation | Planned |
| 4 | Extraction (PDF, DOCX, PPTX, TXT, HTML) and ChromaDB/LlamaIndex indexing | Planned |
| 5 | AI study assistant with citations | Planned |
| 6 | Next.js dashboard | Planned |
| 7 | End-to-end testing and documentation | Planned |
