# Architecture

This document is written for someone evaluating the system's design decisions — a technical reviewer, an interview panel, or a future contributor. It explains *why* each piece exists, not just what it does.

## The central design decision: separating extraction from judgment

The single most important architectural choice in this system is the boundary between two kinds of work:

1. **Extraction** — "what is actually on this page/in these headers/in this timing data?" This is unstructured-to-structured work: parsing HTML, reading HTTP headers, interpreting a Lighthouse JSON blob. LLM agents do this well, but their output should never be trusted as a final verdict, because it isn't reproducible — ask the same model the same question twice and you can get two different severities.

2. **Judgment** — "given these facts, how bad is this, and how many points does it cost?" This must be deterministic. A security finding's severity should not depend on model sampling temperature. It should depend on a documented, versioned threshold that a reviewer can audit.

`backend/app/core/rules_engine.py` enforces this boundary mechanically: it is a pure-Python module with **zero LLM/AI library imports** (there is literally a unit test, `test_no_llm_dependency`, that greps the module source for `anthropic`/`openai`/`langchain` and fails the build if any appear). Every threshold in that file cites its source — Google's official Core Web Vitals bands, the OWASP Secure Headers Project, WCAG 2.1 — so a reviewer doesn't have to trust the system, they can check the rule.

The only LLM call in the entire pipeline lives in `report_agent.py`, and it is explicitly prompted: *you are given already-scored findings; do not change, soften, or escalate any severity or score; your job is narrative only.* If that call fails (no API key, rate limit, network error), `_fallback_summary()` produces a deterministic template instead — the audit never blocks on LLM availability.

This is the same pattern used in production telecom NOC triage: an LLM agent parses an alarm's free-text description, but a rules engine — not the LLM — decides whether that alarm is P1/P2/P3. The domain changed (web infra instead of optical transport), the pattern didn't.

## Agent graph (LangGraph)

```python
# backend/app/agents/supervisor.py
graph.add_node("crawl", node_crawl)
graph.add_node("specialist_agents", node_specialist_agents)
graph.add_node("rules_engine", node_rules_engine)
graph.add_node("report_agent", node_report_agent)

graph.set_entry_point("crawl")
graph.add_edge("crawl", "specialist_agents")
graph.add_edge("specialist_agents", "rules_engine")
graph.add_edge("rules_engine", "report_agent")
graph.add_edge("report_agent", END)
```

This is intentionally a **linear pipeline with one internal fan-out**, not a fully dynamic agent-routing graph. `specialist_agents` is a single LangGraph node that internally runs four independent checks concurrently via `asyncio.gather` (performance, security, links, SEO/accessibility) — there's no need for the LLM-driven routing decisions LangGraph is often used for, because which checks to run is a deterministic function of the user's category selection, not something that needs to be inferred. Using LangGraph's full dynamic-routing machinery here would be architectural overkill; using it for clean state-passing and a typed graph structure is the right amount.

### Why a TypedDict state object (`AuditState`)

Every node reads from and writes to the same shared dict. Each agent only writes its own slice (`raw_findings`, `pages`, `scored_findings`, etc.) — there's no field ownership conflict because the responsibilities are cleanly partitioned by pipeline stage, not by negotiation between agents at runtime. This makes every node trivially unit-testable: call it with a hand-built `AuditState` dict, assert on the returned dict.

## Agent-by-agent breakdown

### Crawler (`utils/crawler.py`)
Breadth-first, same-origin only, robots.txt-aware (via `RobotFileParser`), capped at `max_pages`. Every page fetch is wrapped so that **a single page's failure never aborts the crawl** — `PageSnapshot.error` captures the failure and the BFS continues. This matters because a 10-page audit of a real site will almost always hit at least one slow or broken page; the system should degrade gracefully, not crash.

### Performance Agent
Primary path: Google PageSpeed Insights API (real Lighthouse data — actual LCP/CLS/TTFB, not estimates). **Fallback path**: if the API call fails for any reason (no key, rate limit, timeout, malformed response), the agent falls back to a heuristic built from the crawler's own timing data. The fallback findings are explicitly tagged `"source": "local_heuristic_fallback"` in their evidence and disclosed in the finding's description as *not* true Lighthouse data — the system never silently presents a lower-fidelity number as if it were the real metric.

### Security Agent
Pure mechanical checks: scheme check (HTTP vs HTTPS), header presence against the OWASP baseline set, direct probes for commonly-exposed sensitive paths (`.env`, `.git/config`, `wp-config.php.bak`, etc.), and same-page mixed-content detection. None of this requires an LLM — it's all deterministic HTTP/string inspection, which is also why it's fast.

### SEO/Accessibility Agent
Operates entirely on data the Crawler already extracted (titles, meta descriptions, alt-text counts, H1 counts) — **zero additional HTTP requests**. This is a deliberate politeness choice: the audited site shouldn't be hit with redundant requests just because we're checking multiple categories.

### Link Health Agent
Deduplicates the link set across all crawled pages before checking (`MAX_LINKS_TO_CHECK = 60` cap keeps audits fast on link-heavy sites), uses `HEAD` requests with a `GET` fallback for servers that reject `HEAD` (405/501), and runs checks concurrently with a semaphore (`MAX_CONCURRENT_CHECKS = 10`) to avoid hammering the target.

## Scoring model

```python
score = max(0, 100 - sum(impact for each finding in category))
overall = weighted_average(category_scores, weights={security: 1.4, performance: 1.2, accessibility: 1.0, seo: 0.8, links: 0.8})
```

Security is weighted highest in the overall score because a security finding (e.g. an exposed `.env` file) typically carries legal/compliance/breach risk that dwarfs a missing meta description — this weighting is a judgment call, made explicit and adjustable in one place (`compute_overall_score`), not buried in scattered logic.

Grade bands (A–F) are fixed `(floor, letter)` tuples — also one place, also easy to audit or change.

## Resilience patterns worth calling out

1. **Degraded mode, not failure mode** — PageSpeed API down → local heuristic, not an error. LLM unavailable → template summary, not an error. A single page failing to load → that page gets an `error` field, the rest of the crawl continues.
2. **Idempotent scoring** — `score_finding()` is a pure function. Same input, same output, forever. Proven by `test_same_finding_always_scores_identically`.
3. **Bounded resource usage** — crawl depth capped, link checks capped and deduplicated, concurrent request semaphores everywhere external I/O happens. None of this is accidental; an auditor that can be pointed at an arbitrary URL needs hard ceilings or it becomes its own DoS vector against the target site (or itself).

## What would change for a production (non-portfolio) deployment

- Swap the in-memory `core/store.py` for Redis, so progress events and reports survive a backend restart and are visible across horizontally-scaled replicas.
- Move the audit execution from FastAPI `BackgroundTasks` to a real task queue (Celery/RQ/Arq) so a backend restart doesn't silently drop an in-flight audit.
- Add per-IP/per-key rate limiting on `POST /api/audits` — right now there's nothing stopping someone from pointing this at the same target repeatedly.
- Add a domain allowlist/denylist and a request budget per audit, to make the "audit any URL" feature safe to expose publicly (SSRF and internal-network-scanning risk if not constrained — see `docs/DEPLOYMENT.md` security notes).
