"""
Security Agent
===============
Produces RawFinding objects only. Does NOT decide severity (that's the
RulesEngine's job). This agent's responsibility is purely detection:
"is HTTPS present?", "is this header missing?", "does this path return 200?"

No LLM call is needed for this agent's core checks -- they are all
mechanical HTTP/header inspections. An LLM is only used later, in the
Report Agent, to narrate the *already-scored* findings.
"""

from __future__ import annotations

from urllib.parse import urlparse

import httpx

from app.models.schemas import Category, PageSnapshot, RawFinding
from app.core.rules_engine import REQUIRED_SECURITY_HEADERS, SENSITIVE_PATH_SEVERITY

USER_AGENT = "WebSentryBot/1.0 (+https://github.com/websentry-audit; agentic-auditor)"


async def run_security_checks(
    base_url: str, pages: list[PageSnapshot]
) -> list[RawFinding]:
    findings: list[RawFinding] = []

    parsed = urlparse(base_url)
    if parsed.scheme != "https":
        findings.append(RawFinding(
            category=Category.SECURITY, check_id="sec.missing_https",
            title="No HTTPS", page_url=base_url,
        ))

    # Header checks -- run once per unique page, not per asset
    for page in pages:
        if page.error or not page.headers:
            continue
        for header in REQUIRED_SECURITY_HEADERS:
            if header not in page.headers:
                findings.append(RawFinding(
                    category=Category.SECURITY, check_id="sec.missing_header",
                    title=f"Missing {header}", page_url=page.url,
                    evidence={"header": header},
                ))

        # Mixed content: HTTPS page referencing http:// resources
        if page.url.startswith("https://"):
            for link in page.links_found:
                if link.startswith("http://"):
                    findings.append(RawFinding(
                        category=Category.SECURITY, check_id="sec.mixed_content",
                        title="Mixed content", page_url=page.url,
                        evidence={"resource": link},
                    ))
                    break  # one finding per page is enough signal

    # Exposed sensitive paths -- probe directly, independent of crawl
    findings.extend(await _probe_sensitive_paths(base_url))

    return findings


async def _probe_sensitive_paths(base_url: str) -> list[RawFinding]:
    findings: list[RawFinding] = []
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        for path in SENSITIVE_PATH_SEVERITY:
            url = f"{base_url.rstrip('/')}/{path}"
            try:
                resp = await client.get(url, timeout=8.0, follow_redirects=False)
                if resp.status_code == 200 and len(resp.content) > 0:
                    findings.append(RawFinding(
                        category=Category.SECURITY, check_id="sec.exposed_path",
                        title=f"Exposed: {path}", page_url=base_url,
                        evidence={"path": path, "status_code": resp.status_code},
                    ))
            except httpx.HTTPError:
                continue  # unreachable is the GOOD outcome here, not an error
    return findings
