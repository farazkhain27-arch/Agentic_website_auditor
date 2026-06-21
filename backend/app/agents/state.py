"""
LangGraph State Definition
============================
This TypedDict is the shared state object that flows through every node
in the graph. Each agent node reads what it needs and writes its own
slice of state -- agents never overwrite each other's fields.
"""

from __future__ import annotations

from typing import Optional, TypedDict

from app.models.schemas import (
    AuditStatus,
    Category,
    CategoryScore,
    PageSnapshot,
    RawFinding,
    ScoredFinding,
)


class AuditState(TypedDict, total=False):
    # Input
    audit_id: str
    url: str
    max_pages: int
    categories: list[Category]
    respect_robots_txt: bool

    # Crawler output
    pages: list[PageSnapshot]
    domain: str

    # Specialist agent outputs (raw, unscored)
    raw_findings: list[RawFinding]

    # Rules engine output (scored)
    scored_findings: list[ScoredFinding]
    category_scores: list[CategoryScore]
    overall_score: int
    overall_grade: str

    # Report agent output
    executive_summary: str

    # Control / status
    status: AuditStatus
    progress_pct: int
    error: Optional[str]
