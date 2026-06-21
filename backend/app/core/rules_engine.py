"""
Deterministic Rules Engine
===========================
THIS MODULE NEVER CALLS AN LLM.

Every threshold below is a fixed, documented constant. Given the same
RawFinding twice, this engine always returns the same Severity and the
same score_impact. This is the auditability guarantee that makes the
audit defensible to a security/compliance reviewer -- the same design
principle used in the NOC platform's Triage agent (LLM extracts symptoms,
rules engine decides urgency).

If you need to change a threshold, change it HERE, in one place, with
a comment justifying the source (e.g. Google's official Core Web Vitals
thresholds, OWASP Secure Headers Project, WCAG 2.1).
"""

from __future__ import annotations

from app.models.schemas import (
    Category,
    RawFinding,
    ScoredFinding,
    Severity,
    CategoryScore,
)

# ---------------------------------------------------------------------------
# Threshold tables (cite your sources -- this is what makes it defensible)
# ---------------------------------------------------------------------------

# Google Core Web Vitals official thresholds (web.dev/vitals, 2024 revision)
LCP_THRESHOLDS_MS = {"good": 2500, "needs_improvement": 4000}   # >4000 = poor
CLS_THRESHOLDS = {"good": 0.1, "needs_improvement": 0.25}        # >0.25 = poor
INP_THRESHOLDS_MS = {"good": 200, "needs_improvement": 500}      # >500 = poor
TTFB_THRESHOLDS_MS = {"good": 800, "needs_improvement": 1800}    # >1800 = poor

# Page weight (heuristic, based on HTTP Archive median trends)
PAGE_SIZE_THRESHOLDS_KB = {"good": 1500, "needs_improvement": 3000}

# OWASP Secure Headers Project: headers considered baseline-required
REQUIRED_SECURITY_HEADERS = {
    "strict-transport-security": Severity.HIGH,
    "content-security-policy": Severity.HIGH,
    "x-content-type-options": Severity.MEDIUM,
    "x-frame-options": Severity.MEDIUM,
    "referrer-policy": Severity.LOW,
    "permissions-policy": Severity.LOW,
}

# Paths whose exposure is an immediate critical finding (source/secret leak)
SENSITIVE_PATH_SEVERITY = {
    ".env": Severity.CRITICAL,
    ".git/config": Severity.CRITICAL,
    "wp-config.php.bak": Severity.CRITICAL,
    ".aws/credentials": Severity.CRITICAL,
    "id_rsa": Severity.CRITICAL,
    "backup.sql": Severity.HIGH,
    "phpinfo.php": Severity.HIGH,
}

GRADE_BANDS = [(90, "A"), (80, "B"), (70, "C"), (60, "D"), (0, "F")]


def score_to_grade(score: int) -> str:
    for floor, grade in GRADE_BANDS:
        if score >= floor:
            return grade
    return "F"


# ---------------------------------------------------------------------------
# Per-category rule functions
# ---------------------------------------------------------------------------

def _rule_performance(f: RawFinding) -> ScoredFinding | None:
    if f.check_id == "perf.lcp":
        ms = f.metric_value or 0
        if ms > LCP_THRESHOLDS_MS["needs_improvement"]:
            sev, impact = Severity.HIGH, 18
        elif ms > LCP_THRESHOLDS_MS["good"]:
            sev, impact = Severity.MEDIUM, 8
        else:
            return None  # passes, no finding
        return ScoredFinding(
            category=Category.PERFORMANCE, check_id=f.check_id,
            title="Largest Contentful Paint exceeds recommended threshold",
            severity=sev, score_impact=impact,
            description=f"LCP measured at {ms:.0f}ms on {f.page_url}. "
                        f"Google's 'Good' threshold is <=2500ms.",
            recommendation="Optimize the largest above-the-fold image/text block: "
                           "use modern formats (WebP/AVIF), preload the LCP resource, "
                           "and eliminate render-blocking CSS/JS above the fold.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"LCP>{LCP_THRESHOLDS_MS['needs_improvement']}ms=HIGH, "
                        f">{LCP_THRESHOLDS_MS['good']}ms=MEDIUM",
        )

    if f.check_id == "perf.cls":
        cls = f.metric_value or 0
        if cls > CLS_THRESHOLDS["needs_improvement"]:
            sev, impact = Severity.HIGH, 15
        elif cls > CLS_THRESHOLDS["good"]:
            sev, impact = Severity.MEDIUM, 6
        else:
            return None
        return ScoredFinding(
            category=Category.PERFORMANCE, check_id=f.check_id,
            title="Cumulative Layout Shift exceeds recommended threshold",
            severity=sev, score_impact=impact,
            description=f"CLS measured at {cls:.3f} on {f.page_url} (Good: <=0.1).",
            recommendation="Set explicit width/height on images and embeds, reserve "
                           "space for ads/dynamic content, avoid inserting content "
                           "above existing content after load.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"CLS>{CLS_THRESHOLDS['needs_improvement']}=HIGH, "
                        f">{CLS_THRESHOLDS['good']}=MEDIUM",
        )

    if f.check_id == "perf.page_weight":
        kb = f.metric_value or 0
        if kb > PAGE_SIZE_THRESHOLDS_KB["needs_improvement"]:
            sev, impact = Severity.MEDIUM, 10
        elif kb > PAGE_SIZE_THRESHOLDS_KB["good"]:
            sev, impact = Severity.LOW, 4
        else:
            return None
        return ScoredFinding(
            category=Category.PERFORMANCE, check_id=f.check_id,
            title="Page weight is heavier than recommended",
            severity=sev, score_impact=impact,
            description=f"Total page weight is {kb:.0f}KB on {f.page_url}.",
            recommendation="Compress/lazy-load images, minify JS/CSS, enable "
                           "gzip/brotli compression, and audit third-party scripts.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"weight>{PAGE_SIZE_THRESHOLDS_KB['needs_improvement']}KB=MEDIUM",
        )

    return None


def _rule_security(f: RawFinding) -> ScoredFinding | None:
    if f.check_id == "sec.missing_https":
        return ScoredFinding(
            category=Category.SECURITY, check_id=f.check_id,
            title="Site is not served over HTTPS",
            severity=Severity.CRITICAL, score_impact=40,
            description=f"{f.page_url} was reachable over plain HTTP.",
            recommendation="Obtain a TLS certificate (e.g. Let's Encrypt) and "
                           "force-redirect all HTTP traffic to HTTPS.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied="no-https=CRITICAL",
        )

    if f.check_id == "sec.missing_header":
        header = f.evidence.get("header", "unknown")
        sev = REQUIRED_SECURITY_HEADERS.get(header, Severity.LOW)
        return ScoredFinding(
            category=Category.SECURITY, check_id=f.check_id,
            title=f"Missing security header: {header}",
            severity=sev, score_impact=sev.weight // 2,
            description=f"Response from {f.page_url} did not include the "
                        f"'{header}' header.",
            recommendation=_header_recommendation(header),
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"missing:{header}->{sev.value}",
        )

    if f.check_id == "sec.exposed_path":
        path = f.evidence.get("path", "")
        sev = SENSITIVE_PATH_SEVERITY.get(path, Severity.HIGH)
        return ScoredFinding(
            category=Category.SECURITY, check_id=f.check_id,
            title=f"Sensitive path publicly accessible: {path}",
            severity=sev, score_impact=sev.weight,
            description=f"{f.page_url.rstrip('/')}/{path} returned HTTP 200, "
                        f"indicating it is publicly readable.",
            recommendation="Remove this file from the public web root or block "
                           "it via server config (deny rule in nginx/Apache).",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"exposed:{path}->{sev.value}",
        )

    if f.check_id == "sec.mixed_content":
        return ScoredFinding(
            category=Category.SECURITY, check_id=f.check_id,
            title="Mixed content detected (HTTP resources on HTTPS page)",
            severity=Severity.MEDIUM, score_impact=8,
            description=f"Page {f.page_url} loads one or more resources over "
                        f"plain HTTP while served via HTTPS.",
            recommendation="Update all resource URLs (img/script/link) to use "
                           "HTTPS or protocol-relative paths.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied="mixed-content=MEDIUM",
        )

    return None


def _header_recommendation(header: str) -> str:
    return {
        "strict-transport-security": "Add 'Strict-Transport-Security: max-age=63072000; "
            "includeSubDomains; preload' to enforce HTTPS at the browser level.",
        "content-security-policy": "Define a Content-Security-Policy restricting "
            "script/style/frame sources to trusted origins to mitigate XSS.",
        "x-content-type-options": "Add 'X-Content-Type-Options: nosniff' to prevent "
            "MIME-sniffing attacks.",
        "x-frame-options": "Add 'X-Frame-Options: SAMEORIGIN' (or a frame-ancestors "
            "CSP directive) to prevent clickjacking.",
        "referrer-policy": "Add a 'Referrer-Policy' header (e.g. strict-origin-when-cross-origin) "
            "to limit referrer leakage.",
        "permissions-policy": "Add a 'Permissions-Policy' header to explicitly disable "
            "unused browser features (camera, microphone, geolocation, etc).",
    }.get(header, "Add this header per OWASP Secure Headers guidance.")


def _rule_seo_a11y(f: RawFinding) -> ScoredFinding | None:
    if f.check_id == "seo.missing_title":
        return ScoredFinding(
            category=Category.SEO, check_id=f.check_id,
            title="Missing <title> tag",
            severity=Severity.HIGH, score_impact=15,
            description=f"{f.page_url} has no <title> element.",
            recommendation="Add a unique, descriptive <title> (50-60 chars) to every page.",
            page_url=f.page_url, evidence=f.evidence, rule_applied="no-title=HIGH",
        )
    if f.check_id == "seo.missing_meta_description":
        return ScoredFinding(
            category=Category.SEO, check_id=f.check_id,
            title="Missing meta description",
            severity=Severity.MEDIUM, score_impact=8,
            description=f"{f.page_url} has no meta description tag.",
            recommendation="Add a unique meta description (120-160 chars) summarizing "
                           "the page for search result snippets.",
            page_url=f.page_url, evidence=f.evidence, rule_applied="no-meta-desc=MEDIUM",
        )
    if f.check_id == "a11y.missing_alt":
        count = int(f.metric_value or 0)
        if count == 0:
            return None
        sev = Severity.MEDIUM if count <= 3 else Severity.HIGH
        return ScoredFinding(
            category=Category.ACCESSIBILITY, check_id=f.check_id,
            title=f"{count} image(s) missing alt text",
            severity=sev, score_impact=min(20, count * 3),
            description=f"{count} <img> element(s) on {f.page_url} have no alt attribute.",
            recommendation="Add descriptive alt text to every image; use alt=\"\" "
                           "only for purely decorative images (WCAG 2.1 1.1.1).",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"missing_alt_count={count}",
        )
    if f.check_id == "a11y.heading_structure":
        h1_count = int(f.metric_value or 0)
        if h1_count == 1:
            return None
        sev = Severity.LOW if h1_count == 0 else Severity.MEDIUM
        issue = "no <h1> found" if h1_count == 0 else f"{h1_count} <h1> tags found (should be 1)"
        return ScoredFinding(
            category=Category.SEO, check_id=f.check_id,
            title=f"Improper heading structure: {issue}",
            severity=sev, score_impact=6,
            description=f"{f.page_url}: {issue}.",
            recommendation="Use exactly one <h1> per page representing the main topic; "
                           "structure subsequent headings hierarchically (h2, h3...).",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"h1_count={h1_count}",
        )
    return None


def _rule_links(f: RawFinding) -> ScoredFinding | None:
    if f.check_id == "link.broken":
        status = f.evidence.get("status_code")
        sev = Severity.HIGH if f.evidence.get("is_internal") else Severity.LOW
        return ScoredFinding(
            category=Category.LINKS, check_id=f.check_id,
            title=f"Broken link (HTTP {status})",
            severity=sev, score_impact=sev.weight // 2,
            description=f"Link to {f.evidence.get('target_url')} found on "
                        f"{f.page_url} returned HTTP {status}.",
            recommendation="Update or remove the broken link, or restore the "
                           "missing target resource.",
            page_url=f.page_url, evidence=f.evidence,
            rule_applied=f"broken_link:internal={f.evidence.get('is_internal')}",
        )
    return None


_DISPATCH = {
    Category.PERFORMANCE: _rule_performance,
    Category.SECURITY: _rule_security,
    Category.SEO: _rule_seo_a11y,
    Category.ACCESSIBILITY: _rule_seo_a11y,
    Category.LINKS: _rule_links,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def score_finding(finding: RawFinding) -> ScoredFinding | None:
    """Apply the deterministic rule for this finding's category. Pure function."""
    rule_fn = _DISPATCH.get(finding.category)
    if rule_fn is None:
        return None
    return rule_fn(finding)


def score_findings(raw_findings: list[RawFinding]) -> list[ScoredFinding]:
    scored = []
    for f in raw_findings:
        result = score_finding(f)
        if result is not None:
            scored.append(result)
    return scored


def compute_category_score(category: Category, findings: list[ScoredFinding]) -> CategoryScore:
    """100 - sum(impacts), floored at 0. Deterministic, no LLM."""
    cat_findings = [f for f in findings if f.category == category]
    total_impact = sum(f.score_impact for f in cat_findings)
    score = max(0, 100 - total_impact)

    counts: dict[Severity, int] = {s: 0 for s in Severity}
    for f in cat_findings:
        counts[f.severity] += 1

    top = sorted(
        cat_findings,
        key=lambda f: (-f.severity.weight, -f.score_impact)
    )[:5]

    return CategoryScore(
        category=category,
        score=score,
        grade=score_to_grade(score),
        findings_count=counts,
        top_findings=top,
    )


def compute_overall_score(category_scores: list[CategoryScore]) -> tuple[int, str]:
    """Simple weighted average; security weighted highest since it's the
    category most likely to have business-critical (legal/compliance) impact."""
    if not category_scores:
        return 0, "F"

    weights = {
        Category.SECURITY: 1.4,
        Category.PERFORMANCE: 1.2,
        Category.SEO: 0.8,
        Category.ACCESSIBILITY: 1.0,
        Category.LINKS: 0.8,
    }
    total_weight = sum(weights.get(cs.category, 1.0) for cs in category_scores)
    weighted_sum = sum(cs.score * weights.get(cs.category, 1.0) for cs in category_scores)
    overall = round(weighted_sum / total_weight) if total_weight else 0
    return overall, score_to_grade(overall)
