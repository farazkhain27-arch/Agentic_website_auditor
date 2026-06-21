"""
Report Agent
=============
The ONLY agent in this system that calls an LLM for generative narrative
text. It receives already-scored, already-prioritized findings (the
RulesEngine has already done all severity/scoring work) and its sole job
is to write a clear, prioritized, human-readable executive summary.

Strict constraint enforced via prompt: the LLM is told the scores and
severities explicitly and instructed NOT to invent or alter them -- it is
a writer, not a grader. This is the same separation of concerns used in
the NOC platform's Report agent.
"""

from __future__ import annotations

import os

from anthropic import AsyncAnthropic

from app.models.schemas import CategoryScore, ScoredFinding, Severity

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """You are a senior web infrastructure auditor writing an \
executive summary for a website audit report.

You will be given a list of ALREADY-SCORED findings with fixed severities \
and category scores. These severities and scores were computed by a \
deterministic rules engine before you saw them -- you must NOT change, \
soften, escalate, or re-derive any severity, score, or grade. Your job is \
purely to explain and prioritize in plain English for a non-technical \
stakeholder (e.g. a business owner or product manager), not a security \
engineer.

Write 3-5 short paragraphs:
1. One-sentence overall verdict (mention the overall grade).
2. The most urgent issues (Critical/High only), explained in plain business \
impact terms (e.g. "this could let an attacker..." or "this is likely \
costing you mobile visitors").
3. A short note on quick wins (Low/Medium issues that are cheap to fix).
4. A closing sentence on next steps.

Do not use markdown headers. Do not invent any finding that wasn't given to \
you. Keep the total length under 280 words."""


async def generate_executive_summary(
    url: str,
    overall_score: int,
    overall_grade: str,
    category_scores: list[CategoryScore],
    top_findings: list[ScoredFinding],
) -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return _fallback_summary(url, overall_score, overall_grade, category_scores)

    findings_text = "\n".join(
        f"- [{f.severity.value.upper()}] ({f.category.value}) {f.title}: "
        f"{f.description} | Fix: {f.recommendation}"
        for f in top_findings[:15]
    )
    scores_text = "\n".join(
        f"- {cs.category.value}: {cs.score}/100 ({cs.grade})"
        for cs in category_scores
    )

    user_prompt = f"""Website audited: {url}
Overall score: {overall_score}/100 (Grade {overall_grade})

Category scores:
{scores_text}

Top findings (already scored, do not re-score):
{findings_text}

Write the executive summary now."""

    try:
        client = AsyncAnthropic(api_key=api_key)
        response = await client.messages.create(
            model=MODEL,
            max_tokens=500,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text_blocks = [b.text for b in response.content if b.type == "text"]
        return "\n\n".join(text_blocks).strip()
    except Exception:  # noqa: BLE001 - report narrative is non-critical path
        return _fallback_summary(url, overall_score, overall_grade, category_scores)


def _fallback_summary(
    url: str, overall_score: int, overall_grade: str,
    category_scores: list[CategoryScore],
) -> str:
    """Deterministic template used if the LLM call fails or no API key is
    configured. The audit must still produce a usable report."""
    lines = [
        f"{url} scored {overall_score}/100 overall (Grade {overall_grade})."
    ]
    critical_cats = [cs for cs in category_scores if cs.score < 60]
    if critical_cats:
        names = ", ".join(cs.category.value for cs in critical_cats)
        lines.append(
            f"The following categories need urgent attention: {names}. "
            f"Review the detailed findings below for specific, prioritized fixes."
        )
    else:
        lines.append(
            "No category scored below 60. Review the detailed findings below "
            "for opportunities to close remaining gaps."
        )
    lines.append(
        "(Narrative generated in fallback mode -- LLM summary unavailable.)"
    )
    return " ".join(lines)
