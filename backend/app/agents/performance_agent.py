"""
Performance Agent
====================
Primary path: Google PageSpeed Insights API (real Lighthouse data, free tier,
requires PAGESPEED_API_KEY env var -- works without a key too, at lower
rate limits).

Fallback path: if the PSI API is unreachable, rate-limited, or returns an
error, we fall back to a local heuristic derived from the Crawler's own
timing/size data. This is intentionally a DEGRADED but NON-BLOCKING mode --
the audit should never fail outright just because an external API had an
outage. This mirrors the resilience pattern used in production NOC
monitoring: a secondary data source keeps the system useful when the
primary telemetry feed is down.
"""

from __future__ import annotations

import os

import httpx

from app.models.schemas import Category, PageSnapshot, RawFinding

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
PSI_TIMEOUT = 30.0


async def run_performance_checks(
    base_url: str, pages: list[PageSnapshot]
) -> list[RawFinding]:
    findings = await _try_pagespeed_api(base_url)
    if findings is not None:
        return findings

    # Fallback: heuristic from crawl data only
    return _local_heuristic_findings(pages)


async def _try_pagespeed_api(url: str) -> list[RawFinding] | None:
    api_key = os.getenv("PAGESPEED_API_KEY")
    params = {"url": url, "strategy": "mobile", "category": "performance"}
    if api_key:
        params["key"] = api_key

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(PSI_ENDPOINT, params=params, timeout=PSI_TIMEOUT)
        if resp.status_code != 200:
            return None  # signal caller to use fallback
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        return None

    findings: list[RawFinding] = []
    try:
        audits = data["lighthouseResult"]["audits"]
        lcp_ms = audits["largest-contentful-paint"]["numericValue"]
        cls = audits["cumulative-layout-shift"]["numericValue"]
        ttfb_ms = audits.get("server-response-time", {}).get("numericValue")
        total_bytes = audits.get("total-byte-weight", {}).get("numericValue", 0)

        findings.append(RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            title="LCP", page_url=url, metric_value=lcp_ms, metric_unit="ms",
            evidence={"source": "pagespeed_api"},
        ))
        findings.append(RawFinding(
            category=Category.PERFORMANCE, check_id="perf.cls",
            title="CLS", page_url=url, metric_value=cls, metric_unit="unitless",
            evidence={"source": "pagespeed_api"},
        ))
        findings.append(RawFinding(
            category=Category.PERFORMANCE, check_id="perf.page_weight",
            title="Page weight", page_url=url,
            metric_value=total_bytes / 1024, metric_unit="KB",
            evidence={"source": "pagespeed_api"},
        ))
        if ttfb_ms is not None:
            findings.append(RawFinding(
                category=Category.PERFORMANCE, check_id="perf.ttfb",
                title="TTFB", page_url=url, metric_value=ttfb_ms, metric_unit="ms",
                evidence={"source": "pagespeed_api"},
            ))
    except KeyError:
        return None  # malformed response -> fallback

    return findings


def _local_heuristic_findings(pages: list[PageSnapshot]) -> list[RawFinding]:
    """Degraded-mode estimate using only crawl-time data we already have.
    Not a substitute for real Lighthouse metrics, clearly labeled as such
    in evidence so the report can disclose the data source to the user."""
    findings: list[RawFinding] = []
    for page in pages:
        if page.error or page.load_time_ms is None:
            continue

        # Rough proxy: server response time stands in for a TTFB-like signal.
        # NOT a real LCP measurement -- labeled accordingly.
        findings.append(RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            title="Estimated load time (fallback mode)", page_url=page.url,
            metric_value=page.load_time_ms, metric_unit="ms",
            evidence={"source": "local_heuristic_fallback",
                      "note": "PageSpeed API unavailable; this is raw page "
                              "load time, not true Lighthouse LCP."},
        ))

        if page.html_size_bytes:
            findings.append(RawFinding(
                category=Category.PERFORMANCE, check_id="perf.page_weight",
                title="HTML weight (fallback mode)", page_url=page.url,
                metric_value=page.html_size_bytes / 1024, metric_unit="KB",
                evidence={"source": "local_heuristic_fallback",
                          "note": "HTML size only; does not include images/JS/CSS."},
            ))

    return findings
