from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from rich.console import Console
from rich.table import Table

from repo_pilot.digest.analyzer import analyze_diff

_DEMO_DIFF = """diff --git a/src/auth/session.py b/src/auth/session.py
index 1111111..2222222 100644
--- a/src/auth/session.py
+++ b/src/auth/session.py
@@ -1,4 +1,6 @@
 def run_hook(cmd: str):
-    return cmd
+    import subprocess
+    return subprocess.run(cmd, shell=True)
+
+def lookup_user(cursor, user_id):
+    return cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
diff --git a/README.md b/README.md
index 3333333..4444444 100644
--- a/README.md
+++ b/README.md
@@ -1,2 +1,3 @@
 # Auth Service
+Added session hook helper.
"""


def _read_git_diff(repo: Path, rev_range: str | None) -> str:
    cmd = ["git", "-C", str(repo), "diff"]
    if rev_range:
        cmd.append(rev_range)
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "git diff failed")
    return res.stdout


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="diffdigest",
        description="Generate a structured PR changelog and risk score from a git diff.",
    )
    parser.add_argument("--repo", type=Path, default=Path("."), help="Path to git repository.")
    parser.add_argument("--range", dest="rev_range", default=None, help="Git revision range, e.g. HEAD~1..HEAD.")
    parser.add_argument("--diff-file", type=Path, default=None, help="Read unified diff from file.")
    parser.add_argument("--demo", action="store_true", help="Run on a built-in demo diff.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown digest instead of table.")
    parser.add_argument("--out", type=Path, default=None, help="Write JSON report to path.")
    args = parser.parse_args()

    if args.demo:
        diff_text = _DEMO_DIFF
    elif args.diff_file:
        diff_text = args.diff_file.read_text(encoding="utf-8")
    else:
        diff_text = _read_git_diff(args.repo, args.rev_range)

    report = analyze_diff(diff_text)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report.model_dump(), indent=2), encoding="utf-8")

    console = Console()
    if args.markdown:
        console.print(report.markdown)
        return 0

    table = Table(
        title=f"DiffDigest (Risk: {report.risk_score}/100 - {report.risk_level.upper()})",
        show_lines=True,
    )
    table.add_column("File")
    table.add_column("Category", style="cyan")
    table.add_column("+/-", justify="right")
    table.add_column("Flags", style="yellow")
    for f in report.files:
        table.add_row(f.path, f.category, f"+{f.added}/-{f.removed}", ", ".join(f.flags) or "-")
    console.print(table)
    if report.warnings:
        console.print("\n[bold red]Warnings:[/bold red]")
        for w in report.warnings:
            console.print(f"  - {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

