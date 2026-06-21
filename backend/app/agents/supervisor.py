"""
Supervisor Graph
==================
Wires together: Crawler -> [Security, SEO/A11y, Links, Performance] (parallel
fan-out) -> RulesEngine (deterministic) -> ReportAgent (LLM narrative).

Built with LangGraph's StateGraph. Each node is a plain async function
operating on the shared AuditState dict -- this keeps every node easily
unit-testable in isolation (see backend/tests/).
"""

from __future__ import annotations

import asyncio
from typing import Callable

from langgraph.graph import END, StateGraph

from app.agents.state import AuditState
from app.agents.performance_agent import run_performance_checks
from app.agents.security_agent import run_security_checks
from app.agents.seo_accessibility_agent import run_seo_accessibility_checks
from app.agents.link_health_agent import run_link_health_checks
from app.agents.report_agent import generate_executive_summary
from app.core.rules_engine import (
    score_findings,
    compute_category_score,
    compute_overall_score,
)
from app.models.schemas import AuditStatus, Category
from app.utils.crawler import Crawler

ProgressCallback = Callable[[AuditStatus, str, int], None]


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------

async def node_crawl(state: AuditState) -> AuditState:
    crawler = Crawler(state["url"], respect_robots_txt=state.get("respect_robots_txt", True))
    pages = await crawler.crawl(max_pages=state.get("max_pages", 10))
    return {
        **state,
        "pages": pages,
        "domain": crawler.domain,
        "status": AuditStatus.ANALYZING,
        "progress_pct": 30,
    }


async def node_specialist_agents(state: AuditState) -> AuditState:
    """Fan-out: runs all requested specialist agents concurrently.
    Each returns RawFinding objects, which we simply concatenate -- no
    cross-agent coordination is needed since checks are independent."""
    categories = set(state.get("categories", list(Category)))
    pages = state.get("pages", [])
    url = state["url"]
    domain = state.get("domain", "")

    tasks = []
    if Category.PERFORMANCE in categories:
        tasks.append(run_performance_checks(url, pages))
    if Category.SECURITY in categories:
        tasks.append(run_security_checks(url, pages))
    if Category.LINKS in categories:
        tasks.append(run_link_health_checks(pages, domain))

    results = await asyncio.gather(*tasks) if tasks else []
    raw_findings = [f for batch in results for f in batch]

    # SEO/Accessibility is synchronous (pure computation, no I/O)
    if Category.SEO in categories or Category.ACCESSIBILITY in categories:
        raw_findings.extend(run_seo_accessibility_checks(pages))

    return {
        **state,
        "raw_findings": raw_findings,
        "status": AuditStatus.SCORING,
        "progress_pct": 65,
    }


async def node_rules_engine(state: AuditState) -> AuditState:
    """Deterministic scoring -- no LLM call in this node."""
    raw_findings = state.get("raw_findings", [])
    scored = score_findings(raw_findings)

    category_scores = [
        compute_category_score(cat, scored) for cat in state.get("categories", list(Category))
    ]
    overall_score, overall_grade = compute_overall_score(category_scores)

    return {
        **state,
        "scored_findings": scored,
        "category_scores": category_scores,
        "overall_score": overall_score,
        "overall_grade": overall_grade,
        "status": AuditStatus.REPORTING,
        "progress_pct": 85,
    }


async def node_report_agent(state: AuditState) -> AuditState:
    """The only node that calls an LLM. Scores are already final."""
    scored = state.get("scored_findings", [])
    top_findings = sorted(
        scored, key=lambda f: (-f.severity.weight, -f.score_impact)
    )[:15]

    summary = await generate_executive_summary(
        url=state["url"],
        overall_score=state.get("overall_score", 0),
        overall_grade=state.get("overall_grade", "F"),
        category_scores=state.get("category_scores", []),
        top_findings=top_findings,
    )

    return {
        **state,
        "executive_summary": summary,
        "status": AuditStatus.COMPLETED,
        "progress_pct": 100,
    }


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_audit_graph():
    graph = StateGraph(AuditState)

    graph.add_node("crawl", node_crawl)
    graph.add_node("specialist_agents", node_specialist_agents)
    graph.add_node("rules_engine", node_rules_engine)
    graph.add_node("report_agent", node_report_agent)

    graph.set_entry_point("crawl")
    graph.add_edge("crawl", "specialist_agents")
    graph.add_edge("specialist_agents", "rules_engine")
    graph.add_edge("rules_engine", "report_agent")
    graph.add_edge("report_agent", END)

    return graph.compile()


# Module-level compiled graph, reused across requests
audit_graph = build_audit_graph()


async def run_audit(
    url: str,
    audit_id: str,
    max_pages: int = 10,
    categories: list[Category] | None = None,
    respect_robots_txt: bool = True,
) -> AuditState:
    initial_state: AuditState = {
        "audit_id": audit_id,
        "url": url,
        "max_pages": max_pages,
        "categories": categories or list(Category),
        "respect_robots_txt": respect_robots_txt,
        "status": AuditStatus.CRAWLING,
        "progress_pct": 5,
    }
    final_state = await audit_graph.ainvoke(initial_state)
    return final_state
