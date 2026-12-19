from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from repo_pilot.guard.context import ReviewContext
from repo_pilot.guard.schemas import (
    FindingList,
    GeneratedRegressionTest,
    RepoGuardReport,
    ReviewFinding,
)
from repo_pilot.guard.verifier import run_regression_test

T = TypeVar("T", bound=BaseModel)


class StructuredLLMClient(Protocol):
    def complete_json(self, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        ...


def _extract_json(raw: str) -> str:
    start = raw.find("{")
    end = raw.rfind("}")
    return raw[start : end + 1] if start >= 0 and end > start else raw


class OpenRouterReviewerClient:
    API_URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "openrouter/free",
        timeout_seconds: float = 45.0,
    ) -> None:
        self.api_key = (api_key or os.getenv("OPENROUTER_API_KEY", "")).strip()
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY is required for OpenRouterReviewerClient.")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._http = httpx.Client(timeout=self.timeout_seconds)

    def _post(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": messages,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": "RepoGuard",
        }
        resp = self._http.post(self.API_URL, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def complete_json(self, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        full_system = f"{system_prompt}\n\nRespond ONLY with JSON matching:\n{schema_json}"
        messages = [
            {"role": "system", "content": full_system},
            {"role": "user", "content": user_prompt},
        ]
        raw = self._post(messages)
        try:
            return schema.model_validate_json(_extract_json(raw))
        except (ValidationError, ValueError) as first_err:
            repair = [
                *messages,
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": f"Schema validation failed:\n{first_err}\nReturn ONLY valid JSON.",
                },
            ]
            return schema.model_validate_json(_extract_json(self._post(repair)))


class DemoReviewerClient:
    """Offline demo client simulating parallel Security, Bug, and Test bots."""

    def complete_json(self, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        time.sleep(0.04)
        if "Security Auditor" in system_prompt:
            return FindingList(
                findings=[
                    ReviewFinding(
                        reviewer="security",
                        severity="HIGH",
                        file_path="auth.py",
                        title="Hardcoded fallback secret",
                        description="API secret defaults to a static string in source code.",
                        suggested_fix="Load SECRET_KEY strictly from environment.",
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
                        title="ZeroDivisionError when total == 0",
                        description="calculate_rate(0, 0) crashes with ZeroDivisionError.",
                        suggested_fix="Return 0.0 when total == 0.",
                    )
                ]
            )  # type: ignore[return-value]

        return GeneratedRegressionTest(
            test_filename="test_regression.py",
            target_symbol="calculate_rate",
            test_code=(
                "from auth import calculate_rate\n\n"
                "def test_zero_total_exposes_bug():\n"
                "    assert calculate_rate(0, 0) == 0.0\n"
            ),
        )  # type: ignore[return-value]


def _format_budgeted_context(ctx: ReviewContext, max_chars: int = 12000) -> str:
    if len(ctx.diff_or_code) <= max_chars or not ctx.files_content:
        return ctx.diff_or_code[:max_chars]

    per_file_budget = max(800, max_chars // max(1, len(ctx.files_content)))
    chunks = [
        f"# --- {name} ---\n{content[:per_file_budget]}"
        for name, content in ctx.files_content.items()
    ]
    return "\n\n".join(chunks)[:max_chars]


class ParallelRepoReviewer:
    """Fans out code/diff review to 3 specialized bots in parallel, then verifies generated tests."""

    SECURITY_PROMPT = (
        "You are a Security Auditor. Inspect the code/diff for injection, path traversal, "
        "hardcoded secrets, unsafe eval/subprocess, and auth bypasses. Set reviewer='security'."
    )
    BUG_PROMPT = (
        "You are a Bug & Edge-Case Hunter. Inspect the code/diff for off-by-one errors, "
        "None/null dereferences, resource leaks, and unhandled exceptions. Set reviewer='bug_hunter'."
    )
    TEST_PROMPT = (
        "You are a Regression Test Writer. Write a self-contained pytest file `test_regression.py` "
        "that imports from the target module and verifies edge cases or exposes a bug in the code."
    )

    def __init__(self, client: StructuredLLMClient) -> None:
        self.client = client

    def review(self, ctx: ReviewContext, verify_tests: bool = True) -> RepoGuardReport:
        t0 = time.perf_counter()
        code_body = _format_budgeted_context(ctx)
        user_payload = (
            f"Target: {ctx.target_label}\n"
            f"Files: {', '.join(ctx.files_content.keys()) or 'diff'}\n"
            f"AST Symbols: {', '.join(ctx.symbols) or 'none'}\n\n"
            f"Code / Diff:\n{code_body}"
        )

        with ThreadPoolExecutor(max_workers=3) as pool:
            sec_fut = pool.submit(
                self.client.complete_json, self.SECURITY_PROMPT, user_payload, FindingList
            )
            bug_fut = pool.submit(
                self.client.complete_json, self.BUG_PROMPT, user_payload, FindingList
            )
            test_fut = pool.submit(
                self.client.complete_json, self.TEST_PROMPT, user_payload, GeneratedRegressionTest
            )

            sec_findings = sec_fut.result().findings
            bug_findings = bug_fut.result().findings
            gen_test = test_fut.result()

        all_findings = sorted(
            [*sec_findings, *bug_findings],
            key=lambda f: {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}[f.severity],
        )

        verification = (
            run_regression_test(ctx.files_content, gen_test)
            if verify_tests and ctx.files_content and gen_test.test_code.strip()
            else None
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        return RepoGuardReport(
            target=ctx.target_label,
            symbols_analyzed=ctx.symbols,
            findings=all_findings,
            generated_test=gen_test,
            verification=verification,
            total_latency_ms=total_ms,
        )
