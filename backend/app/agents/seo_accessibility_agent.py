"""
SEO / Accessibility Agent
===========================
Mechanical checks over already-crawled PageSnapshots. No additional HTTP
calls needed -- this agent operates entirely on data the Crawler already
extracted, which keeps the audit fast and avoids redundant requests to the
target site (politeness toward the site being audited).
"""

from __future__ import annotations

from app.models.schemas import Category, PageSnapshot, RawFinding


def run_seo_accessibility_checks(pages: list[PageSnapshot]) -> list[RawFinding]:
    findings: list[RawFinding] = []

    for page in pages:
        if page.error or page.status_code != 200:
            continue

        if not page.title:
            findings.append(RawFinding(
                category=Category.SEO, check_id="seo.missing_title",
                title="Missing title tag", page_url=page.url,
            ))

        if not page.meta_description:
            findings.append(RawFinding(
                category=Category.SEO, check_id="seo.missing_meta_description",
                title="Missing meta description", page_url=page.url,
            ))

        if page.images_missing_alt > 0:
            findings.append(RawFinding(
                category=Category.ACCESSIBILITY, check_id="a11y.missing_alt",
                title="Images missing alt text", page_url=page.url,
                metric_value=float(page.images_missing_alt),
                metric_unit="count",
                evidence={"missing_alt_count": page.images_missing_alt},
            ))

        if page.h1_count != 1:
            findings.append(RawFinding(
                category=Category.SEO, check_id="a11y.heading_structure",
                title="Improper H1 structure", page_url=page.url,
                metric_value=float(page.h1_count),
                metric_unit="count",
            ))

    return findings
