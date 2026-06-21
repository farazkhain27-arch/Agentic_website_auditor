"""
WebSentry Core Data Models
==========================
All inter-agent communication and API contracts are defined here as Pydantic
models. This is intentional: every agent in the LangGraph reads and writes
structured, validated state -- there is no free-text handoff between agents.

Design principle (carried over from the NOC Agentic AI platform):
    LLM agents populate `raw_findings` (unstructured -> structured extraction).
    The RulesEngine (deterministic, in core/rules_engine.py) converts
    `raw_findings` into `ScoredFinding` objects with a fixed severity taxonomy.
    No LLM call ever assigns a severity or a score. This keeps the audit
    auditable and reproducible -- rerunning the same scan on the same raw
    data always yields the same severity, even though the LLM-authored
    narrative text may vary slightly.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class Severity(str, Enum):
    """Fixed severity taxonomy. Order matters for sorting (Critical first)."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

    @property
    def weight(self) -> int:
        """Numeric weight used by the scoring engine (higher = worse)."""
        return {
            Severity.CRITICAL: 40,
            Severity.HIGH: 20,
            Severity.MEDIUM: 10,
            Severity.LOW: 4,
            Severity.INFO: 0,
        }[self]


class Category(str, Enum):
    PERFORMANCE = "performance"
    SECURITY = "security"
    SEO = "seo"
    ACCESSIBILITY = "accessibility"
    LINKS = "links"


class AuditStatus(str, Enum):
    QUEUED = "queued"
    CRAWLING = "crawling"
    ANALYZING = "analyzing"
    SCORING = "scoring"
    REPORTING = "reporting"
    COMPLETED = "completed"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Request / configuration
# ---------------------------------------------------------------------------

class AuditRequest(BaseModel):
    url: str = Field(..., description="Target website URL to audit")
    max_pages: int = Field(
        default=10, ge=1, le=50,
        description="Max pages to crawl for multi-page checks (link health, SEO)"
    )
    categories: list[Category] = Field(
        default_factory=lambda: list(Category),
        description="Which audit categories to run"
    )
    respect_robots_txt: bool = Field(default=True)


# ---------------------------------------------------------------------------
# Raw findings (written by LLM / tool-calling agents, BEFORE scoring)
# ---------------------------------------------------------------------------

class RawFinding(BaseModel):
    """
    An unscored observation produced by a specialist agent.

    Agents only ever describe WHAT they observed (metric_value, evidence).
    They never assign severity -- that is the RulesEngine's job.
    """
    category: Category
    check_id: str = Field(..., description="Stable identifier, e.g. 'sec.missing_hsts'")
    title: str
    metric_value: Optional[float] = None
    metric_unit: Optional[str] = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    page_url: Optional[str] = None
    raw_text: Optional[str] = None  # supporting context for the LLM report writer


# ---------------------------------------------------------------------------
# Scored findings (written by the deterministic RulesEngine)
# ---------------------------------------------------------------------------

class ScoredFinding(BaseModel):
    category: Category
    check_id: str
    title: str
    severity: Severity
    score_impact: int = Field(..., description="Points deducted from category score")
    description: str
    recommendation: str
    page_url: Optional[str] = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    rule_applied: str = Field(..., description="Which threshold/rule fired, for auditability")


class CategoryScore(BaseModel):
    category: Category
    score: int = Field(..., ge=0, le=100)
    grade: str  # A/B/C/D/F derived from score
    findings_count: dict[Severity, int] = Field(default_factory=dict)
    top_findings: list[ScoredFinding] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Crawl artifacts
# ---------------------------------------------------------------------------

class PageSnapshot(BaseModel):
    url: str
    status_code: Optional[int] = None
    load_time_ms: Optional[float] = None
    html_size_bytes: Optional[int] = None
    title: Optional[str] = None
    meta_description: Optional[str] = None
    headers: dict[str, str] = Field(default_factory=dict)
    links_found: list[str] = Field(default_factory=list)
    images_missing_alt: int = 0
    h1_count: int = 0
    error: Optional[str] = None


class LinkCheckResult(BaseModel):
    url: str
    source_page: str
    status_code: Optional[int] = None
    is_internal: bool = True
    ok: bool = True
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Final report
# ---------------------------------------------------------------------------

class AuditReport(BaseModel):
    audit_id: str
    url: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: AuditStatus = AuditStatus.QUEUED
    overall_score: Optional[int] = None
    overall_grade: Optional[str] = None
    category_scores: list[CategoryScore] = Field(default_factory=list)
    pages_crawled: int = 0
    executive_summary: Optional[str] = None  # LLM-authored narrative
    pages: list[PageSnapshot] = Field(default_factory=list)
    broken_links: list[LinkCheckResult] = Field(default_factory=list)
    error: Optional[str] = None

    model_config = ConfigDict(use_enum_values=True)


class AuditProgressEvent(BaseModel):
    """Streamed over SSE/WebSocket while an audit runs."""
    audit_id: str
    status: AuditStatus
    message: str
    progress_pct: int = Field(ge=0, le=100)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
