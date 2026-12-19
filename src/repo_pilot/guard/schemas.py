from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class ReviewFinding(BaseModel):
    reviewer: Literal["security", "bug_hunter"]
    severity: Severity
    file_path: str
    title: str
    description: str
    suggested_fix: str = ""


class FindingList(BaseModel):
    findings: list[ReviewFinding] = Field(default_factory=list)


class GeneratedRegressionTest(BaseModel):
    test_filename: str = "test_regression.py"
    test_code: str
    target_symbol: str = ""


class TestVerificationResult(BaseModel):
    test_filename: str
    executed: bool
    exit_code: int
    output: str = ""


class RepoGuardReport(BaseModel):
    target: str
    symbols_analyzed: list[str] = Field(default_factory=list)
    findings: list[ReviewFinding] = Field(default_factory=list)
    generated_test: GeneratedRegressionTest | None = None
    verification: TestVerificationResult | None = None
    total_latency_ms: int = 0

    @property
    def has_blocking_issues(self) -> bool:
        return any(f.severity in ("CRITICAL", "HIGH") for f in self.findings)

