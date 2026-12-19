from __future__ import annotations

import ast
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ReviewContext:
    target_label: str
    diff_or_code: str
    files_content: dict[str, str]
    symbols: list[str]


def extract_python_symbols(source: str) -> list[str]:
    """Parse Python AST to list top-level functions and classes."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    symbols: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
    return sorted(set(symbols))


def load_git_diff(repo_dir: Path) -> tuple[str, list[str]]:
    """Return (diff_text, changed_py_files) checking unstaged, staged, then last commit."""
    candidates = [
        (["git", "diff", "HEAD"], ["git", "diff", "--name-only", "HEAD"]),
        (["git", "diff", "--cached"], ["git", "diff", "--cached", "--name-only"]),
        (["git", "diff", "HEAD~1..HEAD"], ["git", "diff", "--name-only", "HEAD~1..HEAD"]),
    ]
    for diff_cmd, names_cmd in candidates:
        diff_proc = subprocess.run(diff_cmd, cwd=repo_dir, capture_output=True, text=True)
        if diff_proc.returncode == 0 and diff_proc.stdout.strip():
            names_proc = subprocess.run(names_cmd, cwd=repo_dir, capture_output=True, text=True)
            py_files = [
                line.strip()
                for line in names_proc.stdout.splitlines()
                if line.strip().endswith(".py")
            ]
            return diff_proc.stdout.strip(), py_files
    return "", []


def build_context_from_path(target: Path, use_git_diff: bool = False) -> ReviewContext:
    target = target.resolve()
    files_content: dict[str, str] = {}
    symbols: list[str] = []

    if target.is_file():
        text = target.read_text(encoding="utf-8", errors="replace")
        files_content[target.name] = text
        if target.suffix == ".py":
            symbols.extend(extract_python_symbols(text))
        diff_text = text
    else:
        diff_text = ""
        changed_py: list[str] = []
        if use_git_diff:
            diff_text, changed_py = load_git_diff(target)

        if changed_py:
            for rel in changed_py:
                path = (target / rel).resolve()
                if path.is_file():
                    text = path.read_text(encoding="utf-8", errors="replace")
                    files_content[rel] = text
                    symbols.extend(extract_python_symbols(text))
        else:
            for path in sorted(target.rglob("*.py")):
                if any(part in path.parts for part in ("__pycache__", ".venv", ".git", "dist", "build")):
                    continue
                rel = path.relative_to(target).as_posix()
                text = path.read_text(encoding="utf-8", errors="replace")
                files_content[rel] = text
                symbols.extend(extract_python_symbols(text))

        if not diff_text:
            diff_text = "\n\n".join(
                f"# --- {name} ---\n{content}" for name, content in files_content.items()
            )

    return ReviewContext(
        target_label=str(target),
        diff_or_code=diff_text,
        files_content=files_content,
        symbols=sorted(set(symbols)),
    )
