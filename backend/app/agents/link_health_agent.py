"""
Link Health Agent
===================
Verifies every link discovered during the crawl actually resolves.
Internal broken links are weighted more heavily than external ones in the
RulesEngine (a 404 on your own site is your bug; a dead external link is
lower priority, though still worth flagging).
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse

import httpx

from app.models.schemas import Category, PageSnapshot, RawFinding

USER_AGENT = "WebSentryBot/1.0 (+https://github.com/websentry-audit; agentic-auditor)"
MAX_CONCURRENT_CHECKS = 10
MAX_LINKS_TO_CHECK = 60  # cap to keep audits fast on link-heavy sites


async def run_link_health_checks(
    pages: list[PageSnapshot], domain: str
) -> list[RawFinding]:
    findings: list[RawFinding] = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

    # Build a deduplicated (link, source_page) worklist, capped
    seen: set[str] = set()
    work: list[tuple[str, str]] = []
    for page in pages:
        for link in page.links_found:
            if link in seen:
                continue
            seen.add(link)
            work.append((link, page.url))
            if len(work) >= MAX_LINKS_TO_CHECK:
                break
        if len(work) >= MAX_LINKS_TO_CHECK:
            break

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        tasks = [_check_link(client, semaphore, link, src, domain) for link, src in work]
        results = await asyncio.gather(*tasks)

    for finding in results:
        if finding is not None:
            findings.append(finding)

    return findings


async def _check_link(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    link: str,
    source_page: str,
    domain: str,
) -> RawFinding | None:
    is_internal = urlparse(link).netloc in ("", domain)
    async with semaphore:
        try:
            resp = await client.head(
                link, timeout=10.0, follow_redirects=True,
            )
            status = resp.status_code
            # Some servers reject HEAD; retry with GET if so
            if status in (405, 501):
                resp = await client.get(link, timeout=10.0, follow_redirects=True)
                status = resp.status_code
        except httpx.HTTPError as exc:
            return RawFinding(
                category=Category.LINKS, check_id="link.broken",
                title="Unreachable link", page_url=source_page,
                evidence={
                    "target_url": link, "status_code": "unreachable",
                    "is_internal": is_internal, "error": str(exc),
                },
            )

        if status >= 400:
            return RawFinding(
                category=Category.LINKS, check_id="link.broken",
                title=f"Broken link ({status})", page_url=source_page,
                evidence={
                    "target_url": link, "status_code": status,
                    "is_internal": is_internal,
                },
            )

    return None
