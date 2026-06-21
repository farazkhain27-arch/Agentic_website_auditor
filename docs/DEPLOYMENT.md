# Deployment Guide

This guide covers running WebSentry locally via Docker Compose, the deployment target this project was built and documented for.

> **A note on what's been verified.** Every line of backend logic in this project — the rules engine, the crawler, all five specialist agents, the LangGraph supervisor, the FastAPI routes, and PDF export — has been executed end-to-end against a real, live website inside the build environment, including a successful audit of `pypi.org` that correctly found and graded real accessibility issues. The frontend has been type-checked and production-built with Vite. The one thing that has **not** been run inside this build environment is `docker compose up` itself — the sandbox this project was built in does not have a Docker daemon available. The `docker-compose.yml`, both `Dockerfile`s, and `nginx.conf` are written to standard, well-tested patterns, and the YAML has been validated for syntax — but you should run the steps below yourself and treat the first run as a verification step, not an assumption. If anything doesn't come up cleanly, the Troubleshooting section below covers the most likely causes.

## Prerequisites

- Docker Engine 24+ and Docker Compose v2 (`docker compose version` should work, not just `docker-compose`)
- 2GB free RAM minimum (WeasyPrint + Lighthouse-adjacent libraries aren't tiny)
- (Optional) An Anthropic API key — for the LLM-authored executive summary
- (Optional) A Google PageSpeed Insights API key — for real Core Web Vitals data

Neither optional key is required to run the app. Without them, the system runs in its documented fallback modes (see `docs/ARCHITECTURE.md` → Resilience patterns).

## Step-by-step

### 1. Clone and configure

```bash
git clone <this-repo-url> websentry
cd websentry
cp .env.example .env
```

Edit `.env`:

```bash
ANTHROPIC_API_KEY=sk-ant-...   # optional — leave blank to use fallback summaries
PAGESPEED_API_KEY=...          # optional — leave blank to use fallback heuristics (lower fidelity)
```

### 2. Build and start

```bash
docker compose up --build
```

First build will take a few minutes (WeasyPrint's system dependencies and the npm install both take real time). Subsequent builds are cached and much faster.

You should see two containers come up:
- `websentry-backend` on port `8000`
- `websentry-frontend` on port `3000`

### 3. Verify

```bash
curl http://localhost:8000/health
# Expect: {"status":"ok","service":"websentry-backend"}
```

Open **http://localhost:3000** in a browser. You should see the WebSentry landing page with the command-bar URL input.

### 4. Run a test audit

Paste in a real URL (e.g. `https://example.com` or your own site) and click "run audit". Watch the live agent log stream progress, then review the scored report.

### 5. Stop

```bash
docker compose down
```

Add `-v` if you want to remove the network/volumes too (there's no persistent volume in this build — the audit store is in-memory and intentionally ephemeral; see Limitations in the main README).

## Running backend and frontend separately (no Docker)

Useful for active development with hot-reload.

**Backend:**
```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...   # optional
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

Vite's dev server (default port 5173) proxies `/api/*` to `http://localhost:8000` — see `vite.config.ts`. Open `http://localhost:5173`.

## Environment variables reference

| Variable | Required | Default behavior if unset | Where used |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | No | Deterministic template summary instead of LLM narrative | `app/agents/report_agent.py` |
| `PAGESPEED_API_KEY` | No | PSI API still called without a key (lower rate limit); if that fails too, local heuristic fallback | `app/agents/performance_agent.py` |
| `VITE_API_BASE_URL` | No (build-time, frontend only) | Defaults to `/api`, relying on the nginx reverse proxy | `frontend/vite.config.ts`, `Dockerfile` build arg |

## Networking model

```
Browser ──▶ frontend:80 (nginx) ──┬─▶ /              → serves React static build
                                    └─▶ /api/* and /health → proxied to backend:8000
```

The frontend container never talks to the backend by its external port mapping — it uses the Docker Compose network alias `backend` directly (`proxy_pass http://backend:8000/api/;` in `nginx.conf`), since both containers share the `websentry-net` bridge network defined in `docker-compose.yml`. This means the backend's port 8000 doesn't need to be exposed to the host at all in a real deployment — it's mapped to the host in this build purely for local debugging/`curl` convenience.

**SSE (Server-Sent Events) note:** the live agent-log stream (`/api/audits/{id}/stream`) requires `proxy_buffering off` and `chunked_transfer_encoding off` in the nginx config, which are already set — without them, nginx buffers the whole response and the live-progress effect breaks (you'd see nothing until the stream closes). If you put another reverse proxy in front of this stack (e.g. an ALB, Cloudflare, Traefik), make sure SSE/streaming passthrough is enabled there too.

## Production hardening checklist (not done in this build, intentionally scoped out)

This project is built and documented as a **portfolio-grade local/demo deployment**, per the original scope. If you take this toward a real production deployment, prioritize in this order:

1. **Restrict CORS** — `app/main.py` currently allows `allow_origins=["*"]`. Lock this to your actual frontend origin.
2. **Add SSRF protection** — the crawler will fetch whatever URL it's given. Before exposing this publicly, add a denylist for private IP ranges (`169.254.x.x`, `10.x.x.x`, `192.168.x.x`, `localhost`, cloud metadata endpoints like `169.254.169.254`) so the "audit any URL" feature can't be used to probe your own internal network.
3. **Rate-limit `POST /api/audits`** — nothing currently stops repeated/abusive audit requests against the same or different targets.
4. **Move the audit store to Redis** — `app/core/store.py` is in-memory; a backend restart drops all audit history and in-flight progress subscribers.
5. **Move audit execution off FastAPI `BackgroundTasks`** to a real task queue (Celery/RQ/Arq) so long-running audits survive a backend redeploy.
6. **Pin and scan dependencies** — `requirements.txt` and `package.json` are pinned to specific versions in this build; add Dependabot/Renovate and a vulnerability scan (`pip-audit`, `npm audit`) to your CI.

## Troubleshooting

**`docker compose up` fails on the backend build with a WeasyPrint/Cairo/Pango error.**
WeasyPrint needs native system libraries (`libpango`, `libcairo`, `libgdk-pixbuf`) which are installed via `apt-get` in `backend/Dockerfile`. If your base image or package mirror differs, you may need to adjust the package names for your distro. This is the single most likely point of friction since it depends on OS-level packages, not just Python packages.

**Frontend loads but every audit immediately fails with a network error.**
Check that nginx's `proxy_pass http://backend:8000/api/;` resolves — this only works inside the Compose network. If you're running the frontend container standalone (not via `docker compose up`), it won't be able to reach a bare `backend` hostname; either run via Compose or set `VITE_API_BASE_URL` to a full URL at build time.

**SSE stream never sends progress updates / UI hangs at 5%.**
Almost always a proxy buffering issue. If you've added another layer in front of nginx (cloud load balancer, CDN), confirm it passes through `text/event-stream` responses without buffering.

**PageSpeed API calls return 429 / rate limited.**
Expected without a `PAGESPEED_API_KEY` — Google's anonymous quota is low. Either add a free API key or accept the local heuristic fallback (the report will disclose which mode was used).

**Backend container is "unhealthy" and frontend never starts (it depends on `service_healthy`).**
Check `docker compose logs backend` — the healthcheck hits `/health` after a 10s start period. If the backend is crashing on startup, this is almost always a missing system dependency for WeasyPrint (see first item above) or a Python dependency version mismatch — confirm `pip install -r requirements.txt` completed without errors in the build logs.
