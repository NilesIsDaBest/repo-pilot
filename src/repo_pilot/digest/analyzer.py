from __future__ import annotations

import re

from repo_pilot.digest.schemas import Category, DigestReport, FileChange

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_SECURITY_PATH_TOKENS = ("auth", "token", "secret", "crypt", "oauth", "perm", "policy", "password")
_CONFIG_EXTS = (".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".env")
_DOC_EXTS = (".md", ".rst", ".txt")
_SECRET_LINE_RE = re.compile(
    r"(?:api[_-]?key|secret|password|bearer\s+)[=:\s]+['\"]?[A-Za-z0-9_\-]{16,}",
    re.IGNORECASE,
)
_RISKY_CODE_PATTERNS = [
    ("subprocess_shell", re.compile(r"\bshell\s*=\s*True\b")),
    ("eval_or_exec", re.compile(r"\b(?:eval|exec)\s*\(")),
    ("sql_format", re.compile(r"execute\(\s*f['\"]", re.IGNORECASE)),
    ("potential_secret", _SECRET_LINE_RE),
]


def _classify_path(path: str) -> Category:
    lower = path.lower()
    if "test" in lower or lower.endswith("_test.py") or "/tests/" in lower:
        return "test"
    if lower.endswith(_DOC_EXTS):
        return "docs"
    if any(tok in lower for tok in _SECURITY_PATH_TOKENS):
        return "security"
    if lower.endswith(_CONFIG_EXTS) or "dockerfile" in lower:
        return "config"
    return "feature"


def parse_unified_diff(diff_text: str) -> list[FileChange]:
    files: list[FileChange] = []
    current: FileChange | None = None
    seen_flags: set[str] = set()

    for line in diff_text.splitlines():
        m = _DIFF_HEADER_RE.match(line)
        if m:
            if current is not None:
                current.flags = sorted(seen_flags)
                files.append(current)
            path = m.group(2)
            current = FileChange(path=path, category=_classify_path(path))
            seen_flags = set()
            continue

        if current is None:
            continue

        if line.startswith("+++ ") or line.startswith("--- "):
            continue

        if line.startswith("+"):
            current.added += 1
            body = line[1:]
            for flag_name, pattern in _RISKY_CODE_PATTERNS:
                if pattern.search(body):
                    seen_flags.add(flag_name)
            if re.search(r"\b(fix|bug|patch|crash)\b", body, re.IGNORECASE) and current.category == "feature":
                current.category = "bugfix"
        elif line.startswith("-"):
            current.removed += 1

    if current is not None:
        current.flags = sorted(seen_flags)
        files.append(current)

    return files


def render_markdown(report: DigestReport) -> str:
    lines = [
        f"## PR Digest (Risk: {report.risk_score}/100 - {report.risk_level.upper()})",
        "",
        report.summary,
        "",
        "| File | Category | +/- | Flags |",
        "| --- | --- | --- | --- |",
    ]
    for f in report.files:
        flags = ", ".join(f.flags) if f.flags else "-"
        lines.append(f"| `{f.path}` | {f.category} | +{f.added}/-{f.removed} | {flags} |")

    if report.warnings:
        lines.append("")
        lines.append("### Warnings")
        for w in report.warnings:
            lines.append(f"- {w}")

    return "\n".join(lines)


def analyze_diff(diff_text: str) -> DigestReport:
    files = parse_unified_diff(diff_text)
    total_added = sum(f.added for f in files)
    total_removed = sum(f.removed for f in files)
    has_test_changes = any(f.category == "test" for f in files)

    risk = 0
    warnings: list[str] = []

    churn = total_added + total_removed
    risk += min(30, churn // 15)

    code_changes = [f for f in files if f.category not in ("docs", "test")]
    if code_changes and not has_test_changes:
        risk += 20
        warnings.append("Code changed without corresponding test updates.")

    for f in files:
        if f.category == "security":
            risk += 20
            warnings.append(f"Security-sensitive file modified: {f.path}")
        if f.category == "config":
            risk += 10
        for flag in f.flags:
            if flag == "potential_secret":
                risk += 35
                warnings.append(f"Possible hardcoded secret detected in {f.path}")
            else:
                risk += 18
                warnings.append(f"Risky pattern '{flag}' added in {f.path}")

    risk_score = min(100, risk)
    if risk_score >= 60:
        risk_level = "high"
    elif risk_score >= 30:
        risk_level = "medium"
    else:
        risk_level = "low"

    summary = (
        f"Touched {len(files)} file(s) (+{total_added}/-{total_removed} lines). "
        f"Tests updated: {'yes' if has_test_changes else 'no'}."
    )

    report = DigestReport(
        total_files=len(files),
        total_added=total_added,
        total_removed=total_removed,
        risk_score=risk_score,
        risk_level=risk_level,
        has_test_changes=has_test_changes,
        summary=summary,
        warnings=warnings,
        files=files,
    )
    report.markdown = render_markdown(report)
    return report

