"""
Rules Engine Tests
====================
These tests are the proof point for the project's central claim: given the
same RawFinding, the engine ALWAYS returns the same Severity/score. This is
what makes the audit defensible -- run it twice, get the same verdict.
"""

import pytest

from app.core.rules_engine import (
    score_finding,
    score_findings,
    compute_category_score,
    compute_overall_score,
    score_to_grade,
)
from app.models.schemas import Category, RawFinding, Severity


class TestDeterminism:
    """The single most important property of this module."""

    def test_same_finding_always_scores_identically(self):
        finding = RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            title="LCP", page_url="https://example.com",
            metric_value=5000.0, metric_unit="ms",
        )
        result_1 = score_finding(finding)
        result_2 = score_finding(finding)
        assert result_1 is not None
        assert result_1.severity == result_2.severity
        assert result_1.score_impact == result_2.score_impact

    def test_no_llm_dependency(self):
        """Rules engine module must not import anthropic/openai/langchain."""
        import app.core.rules_engine as engine_module
        source = open(engine_module.__file__).read()
        assert "anthropic" not in source.lower()
        assert "openai" not in source.lower()
        assert "langchain" not in source.lower()


class TestPerformanceRules:
    def test_lcp_good_produces_no_finding(self):
        finding = RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            page_url="https://x.com", title="LCP", metric_value=2000.0,
        )
        assert score_finding(finding) is None

    def test_lcp_poor_is_high_severity(self):
        finding = RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            page_url="https://x.com", title="LCP", metric_value=4500.0,
        )
        result = score_finding(finding)
        assert result.severity == Severity.HIGH

    def test_lcp_needs_improvement_is_medium(self):
        finding = RawFinding(
            category=Category.PERFORMANCE, check_id="perf.lcp",
            page_url="https://x.com", title="LCP", metric_value=3000.0,
        )
        result = score_finding(finding)
        assert result.severity == Severity.MEDIUM


class TestSecurityRules:
    def test_missing_https_is_critical(self):
        finding = RawFinding(
            category=Category.SECURITY, check_id="sec.missing_https",
            page_url="http://x.com", title="No HTTPS",
        )
        result = score_finding(finding)
        assert result.severity == Severity.CRITICAL
        assert result.score_impact == 40

    def test_exposed_env_file_is_critical(self):
        finding = RawFinding(
            category=Category.SECURITY, check_id="sec.exposed_path",
            page_url="https://x.com", title="Exposed",
            evidence={"path": ".env", "status_code": 200},
        )
        result = score_finding(finding)
        assert result.severity == Severity.CRITICAL

    def test_missing_hsts_is_high(self):
        finding = RawFinding(
            category=Category.SECURITY, check_id="sec.missing_header",
            page_url="https://x.com", title="Missing header",
            evidence={"header": "strict-transport-security"},
        )
        result = score_finding(finding)
        assert result.severity == Severity.HIGH


class TestScoring:
    def test_score_floors_at_zero(self):
        findings = [
            RawFinding(
                category=Category.SECURITY, check_id="sec.missing_https",
                page_url="http://x.com", title="No HTTPS",
            )
            for _ in range(5)  # 5 x 40 impact = 200, should floor at 0
        ]
        scored = score_findings(findings)
        cat_score = compute_category_score(Category.SECURITY, scored)
        assert cat_score.score == 0
        assert cat_score.grade == "F"

    def test_perfect_score_is_grade_a(self):
        cat_score = compute_category_score(Category.SEO, [])
        assert cat_score.score == 100
        assert cat_score.grade == "A"

    @pytest.mark.parametrize("score,expected_grade", [
        (95, "A"), (85, "B"), (75, "C"), (65, "D"), (10, "F"),
    ])
    def test_grade_bands(self, score, expected_grade):
        assert score_to_grade(score) == expected_grade

    def test_overall_score_weights_security_highest(self):
        from app.models.schemas import CategoryScore
        scores = [
            CategoryScore(category=Category.SECURITY, score=0, grade="F"),
            CategoryScore(category=Category.SEO, score=100, grade="A"),
        ]
        overall, _ = compute_overall_score(scores)
        # Security weight 1.4 vs SEO weight 0.8 -> overall should be < 50
        # (simple average would be 50)
        assert overall < 50
