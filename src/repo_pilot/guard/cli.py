from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from rich.console import Console
from rich.table import Table

from repo_pilot.guard.context import build_context_from_path
from repo_pilot.guard.reviewers import (
    DemoReviewerClient,
    OpenRouterReviewerClient,
    ParallelRepoReviewer,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="repoguard",
        description="RepoGuard: Parallel multi-agent PR reviewer and regression-test generator.",
    )
    parser.add_argument("target", nargs="?", default=".", help="File or repository directory to review.")
    parser.add_argument("--diff", action="store_true", help="Use `git diff` instead of full files.")
    parser.add_argument("--model", default="openrouter/free", help="OpenRouter model ID.")
    parser.add_argument("--out", default="repoguard_report.json", help="Output JSON report path.")
    parser.add_argument("--demo", action="store_true", help="Run offline demo against a sample buggy module.")
    args = parser.parse_args()

    console = Console()
    if args.demo:
        with tempfile.TemporaryDirectory(prefix="repoguard_demo_") as tmp:
            demo_file = Path(tmp) / "auth.py"
            demo_file.write_text(
                "SECRET = 'dev-secret'\n"
                "def calculate_rate(hits: int, total: int) -> float:\n"
                "    return hits / total\n",
                encoding="utf-8",
            )
            ctx = build_context_from_path(Path(tmp))
            reviewer = ParallelRepoReviewer(client=DemoReviewerClient())
            report = reviewer.review(ctx, verify_tests=True)
    else:
        ctx = build_context_from_path(Path(args.target), use_git_diff=args.diff)
        reviewer = ParallelRepoReviewer(client=OpenRouterReviewerClient(model=args.model))
        report = reviewer.review(ctx, verify_tests=True)

    table = Table(title=f"RepoGuard Findings ({len(report.findings)})")
    table.add_column("Severity")
    table.add_column("Reviewer", style="cyan")
    table.add_column("File")
    table.add_column("Title")

    for f in report.findings:
        sev_style = "red" if f.severity in ("CRITICAL", "HIGH") else "yellow"
        table.add_row(f"[{sev_style}]{f.severity}[/{sev_style}]", f.reviewer, f.file_path, f.title)

    console.print(table)
    if report.verification:
        console.print(
            f"Regression test `{report.verification.test_filename}` exit={report.verification.exit_code} "
            f"({report.total_latency_ms} ms total)"
        )
        if report.verification.exit_code != 0 and report.verification.output:
            console.print(f"[dim]{report.verification.output}[/dim]")

    Path(args.out).write_text(report.model_dump_json(indent=2), encoding="utf-8")
    if args.demo:
        return 0
    return 1 if report.has_blocking_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
