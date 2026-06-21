# WebSentry — Agentic Website Auditor

WebSentry is a multi-agent system that audits a website end-to-end: performance, security posture, SEO/accessibility, and link health — and explains what's wrong in plain English, with a prioritized fix list and an exportable PDF report.

Paste a URL. Get a graded, evidence-backed audit in under a minute.

## Why this exists

Most "website checker" tools fall into two camps: rule-based linters that spit out a wall of unexplained warnings, or LLM wrappers that ask a model to "grade this website" and get an unreliable, unreproducible score. WebSentry does neither.

**The core design decision:** LLM agents only ever extract and describe what they observe (raw HTML, headers, timing data). A separate, deterministic rules engine — fixed thresholds, no model call — converts those observations into severity and score. An LLM is used exactly once, at the very end, to turn already-scored findings into a readable narrative summary. It is explicitly instructed not to alter any score.

This means:
- Running the same audit twice gives you the same severities and scores, every time.
- Every score is traceable to a named rule (`rule_applied` field on every finding) — you can show a security reviewer exactly why something was flagged Critical vs Medium.
- If the LLM call fails or no API key is configured, the audit still completes — a deterministic fallback summary is used instead of the AI-authored one.

This separation-of-concerns pattern (LLM for unstructured extraction, deterministic engine for decisions) is the same architecture used in production NOC/AIOps triage systems, applied here to web auditing.

## What it checks

| Category | Examples |
|---|---|
| **Performance** | Core Web Vitals (LCP, CLS), TTFB, total page weight — via Google PageSpeed Insights API, with a local heuristic fallback if the API is unavailable |
| **Security** | HTTPS enforcement, OWASP baseline security headers (HSTS, CSP, X-Frame-Options, etc.), exposed sensitive paths (`.env`, `.git/config`, backup files), mixed content |
| **SEO** | Missing/duplicate titles, missing meta descriptions, heading structure (H1 count) |
| **Accessibility** | Missing `alt` text on images, heading hierarchy (WCAG 2.1 references) |
| **Link Health** | Broken internal/external links across the crawled pages, weighted by internal vs external |

## Architecture

```
                    ┌──────────────┐
   URL in  ────────▶│  Supervisor  │
                     │  (LangGraph) │
                     └──────┬───────┘
                            │
                     ┌──────▼───────┐
                     │   Crawler    │  BFS crawl, up to N pages, robots.txt-aware
                     └──────┬───────┘
                            │ fan-out (concurrent)
         ┌──────────┬───────┼───────┬──────────┐
         ▼          ▼       ▼       ▼          ▼
    Performance  Security  SEO/   Link Health
      Agent       Agent   A11y     Agent
                          Agent
         │          │       │       │
         └──────────┴───────┴───────┘
                            │
                     ┌──────▼───────┐
                     │ Rules Engine │  ← deterministic, NO LLM call
                     │  (scoring)   │     fixed thresholds, documented sources
                     └──────┬───────┘
                            │
                     ┌──────▼───────┐
                     │Report Agent  │  ← the ONLY LLM call in the system
                     │ (narrative)  │     writes prose for already-scored findings
                     └──────┬───────┘
                            │
                     Graded report + PDF
```

Full technical writeup: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Tech stack

- **Backend**: Python, FastAPI, LangGraph (agent orchestration), httpx + BeautifulSoup (crawling), WeasyPrint (PDF generation), Anthropic API (Claude, report narrative only)
- **Frontend**: React 18, TypeScript, Vite — no UI framework dependency, hand-rolled design system
- **Deployment**: Docker Compose (backend + frontend as separate containers, nginx reverse-proxying the frontend to the API)

## Quick start (Docker Compose)

```bash
git clone <this-repo>
cd websentry
cp .env.example .env
# Edit .env — both keys are optional, see docs/DEPLOYMENT.md for fallback behavior
docker compose up --build
```

Then open **http://localhost:3000**.

Full setup, environment variables, and troubleshooting: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)

## Quick start (no Docker, local dev)

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Frontend dev server runs on `http://localhost:5173` and proxies `/api` to the backend on port 8000.

## Running tests

```bash
cd backend
pip install -r requirements.txt pytest
pytest tests/ -v
```

The test suite focuses on proving the rules engine's determinism guarantee — see `backend/tests/test_rules_engine.py`.

## Demo

A standalone, dependency-free HTML demo (pre-recorded findings, no backend required) is in [`demo/`](demo/) — useful for sharing a working preview without deploying anything.

## Project structure

```
websentry/
├── backend/
│   ├── app/
│   │   ├── agents/        # LangGraph supervisor + specialist agents
│   │   ├── core/          # rules_engine.py (deterministic scoring), store.py
│   │   ├── api/           # FastAPI routes
│   │   ├── models/        # Pydantic schemas (shared contracts)
│   │   └── utils/         # crawler, PDF export
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/    # ScanCommandBar, ScanTerminal, ScoreGauge, etc.
│   │   ├── services/      # API client (REST + SSE)
│   │   └── types/         # TypeScript types mirroring backend schemas
│   └── Dockerfile
├── docs/
│   ├── ARCHITECTURE.md
│   └── DEPLOYMENT.md
├── demo/
│   └── standalone-demo.html
└── docker-compose.yml
```

## Limitations (disclosed deliberately)

- Crawl is same-origin only, breadth-first, capped at `max_pages` (default 10, max 50) — this is a portfolio/demo-scale auditor, not a full-site enterprise crawler.
- Performance metrics depend on the Google PageSpeed Insights API; without a key, results are rate-limited and may occasionally fall back to a local (less precise) heuristic — this is intentional and disclosed in the report rather than hidden.
- The in-memory audit store (`backend/app/core/store.py`) is single-instance only. A multi-replica production deployment would need Redis — see the note in `docs/DEPLOYMENT.md`.
- No authentication/rate-limiting on the API in this build — add an API gateway or auth middleware before exposing publicly.
