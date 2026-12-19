from __future__ import annotations

import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from repo_pilot.guard.context import build_context_from_path, extract_python_symbols
from repo_pilot.guard.reviewers import DemoReviewerClient, ParallelRepoReviewer
from repo_pilot.guard.schemas import FindingList, GeneratedRegressionTest, ReviewFinding

T = TypeVar("T", bound=BaseModel)


class MockParallelReviewerClient:
    """Simulates 3 parallel bots with small artificial latency to verify fan-out & test execution."""

    def complete_json(self, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        time.sleep(0.05)
        if "Security Auditor" in system_prompt:
            return FindingList(
                findings=[
                    ReviewFinding(
                        reviewer="security",
                        severity="HIGH",
                        file_path="auth.py",
                        title="Hardcoded fallback secret",
                        description="Secret token defaults to a static string.",
                        suggested_fix="Require SECRET_KEY from environment.",
                    )
                ]
            )  # type: ignore[return-value]

        if "Bug & Edge-Case Hunter" in system_prompt:
            return FindingList(
                findings=[
                    ReviewFinding(
                        reviewer="bug_hunter",
                        severity="MEDIUM",
                        file_path="auth.py",
                        title="Zero division when total is 0",
                        description="calculate_rate(0, 0) raises ZeroDivisionError.",
                        suggested_fix="Guard total == 0.",
                    )
                ]
            )  # type: ignore[return-value]

        return GeneratedRegressionTest(
            test_filename="test_regression.py",
            target_symbol="calculate_rate",
            test_code=(
                "import pytest\n"
                "from auth import calculate_rate\n\n"
                "def test_zero_total_exposes_bug():\n"
                "    assert calculate_rate(0, 0) == 0.0\n"
            ),
        )  # type: ignore[return-value]


def test_ast_symbol_extraction() -> None:
    src = "class Service:\n    def run(self): pass\n\ndef helper(): return 1\n"
    symbols = extract_python_symbols(src)
    assert symbols == ["Service", "helper", "run"]


def test_parallel_review_and_verifiable_regression_test(tmp_path: Path) -> None:
    target_file = tmp_path / "auth.py"
    target_file.write_text(
        "SECRET = 'dev-secret'\n"
        "def calculate_rate(hits: int, total: int) -> float:\n"
        "    return hits / total\n",
        encoding="utf-8",
    )

    ctx = build_context_from_path(tmp_path)
    reviewer = ParallelRepoReviewer(client=MockParallelReviewerClient())
    report = reviewer.review(ctx, verify_tests=True)

    assert "calculate_rate" in report.symbols_analyzed
    assert len(report.findings) == 2
    assert report.findings[0].severity == "HIGH"
    assert report.has_blocking_issues is True
    assert report.verification is not None
    assert report.verification.executed is True
    # The generated regression test actually catches ZeroDivisionError in auth.py!
    assert report.verification.exit_code != 0
    assert "ZeroDivisionError" in report.verification.output


def test_demo_reviewer_client_runs_end_to_end(tmp_path: Path) -> None:
    (tmp_path / "auth.py").write_text(
        "SECRET = 'dev-secret'\n"
        "def calculate_rate(hits: int, total: int) -> float:\n"
        "    return hits / total\n",
        encoding="utf-8",
    )
    ctx = build_context_from_path(tmp_path)
    report = ParallelRepoReviewer(client=DemoReviewerClient()).review(ctx, verify_tests=True)

    assert len(report.findings) == 2
    assert report.verification is not None
    assert report.verification.exit_code != 0
    assert "ZeroDivisionError" in report.verification.output

