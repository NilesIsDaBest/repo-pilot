from __future__ import annotations

import ast
import re
from pathlib import Path

from repo_pilot.pack.schemas import PackedContext, PackedFile

_IGNORED_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", "dist", "build", ".gradle"}
_TEXT_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".kt", ".java", ".md", ".toml", ".json", ".yaml", ".yml"}
_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 chars per token)."""
    return max(1, (len(text) + 3) // 4) if text else 0


def _extract_symbols(path: Path, text: str) -> list[str]:
    if path.suffix != ".py":
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    return sorted(
        {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
    )


def _relevance_score(rel_path: str, text: str, symbols: list[str], query_terms: set[str]) -> float:
    if not query_terms:
        return 1.0
    path_terms = set(_TOKEN_RE.findall(rel_path.lower()))
    sym_terms = set(_TOKEN_RE.findall(" ".join(symbols).lower()))
    body_terms = set(_TOKEN_RE.findall(text.lower()))
    score = 0.0
    for term in query_terms:
        if term in path_terms:
            score += 3.0
        if term in sym_terms:
            score += 4.0
        if term in body_terms:
            score += 1.0
    return score


def pack_repository(root: Path, query: str = "", token_budget: int = 3000) -> PackedContext:
    root = root.resolve()
    query_terms = set(_TOKEN_RE.findall(query.lower()))

    candidates: list[tuple[str, str, list[str], int, float]] = []
    total_repo_tokens = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _IGNORED_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in _TEXT_EXTS:
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        tokens = estimate_tokens(text)
        total_repo_tokens += tokens
        symbols = _extract_symbols(path, text)
        score = _relevance_score(rel, text, symbols, query_terms)
        candidates.append((rel, text, symbols, tokens, score))

    candidates.sort(key=lambda item: (-item[4], item[3], item[0]))

    packed: list[PackedFile] = []
    used = 0
    skipped = 0

    for rel, text, symbols, tokens, score in candidates:
        if query_terms and score == 0.0:
            skipped += 1
            continue
        remaining = token_budget - used
        if remaining <= 40:
            skipped += 1
            continue

        if tokens <= remaining:
            packed.append(
                PackedFile(path=rel, score=score, tokens=tokens, symbols=symbols, content=text)
            )
            used += tokens
        else:
            char_cap = remaining * 4
            clipped = text[:char_cap].rstrip() + "\n# ... [truncated to fit budget]"
            clipped_tokens = estimate_tokens(clipped)
            packed.append(
                PackedFile(
                    path=rel,
                    score=score,
                    tokens=clipped_tokens,
                    symbols=symbols,
                    truncated=True,
                    content=clipped,
                )
            )
            used += clipped_tokens
            break

    savings_pct = (
        round(((total_repo_tokens - used) / total_repo_tokens) * 100.0, 1)
        if total_repo_tokens > 0
        else 0.0
    )
    return PackedContext(
        root=str(root),
        query=query,
        token_budget=token_budget,
        total_repo_tokens=total_repo_tokens,
        packed_tokens=used,
        savings_pct=max(0.0, savings_pct),
        files=packed,
        skipped_files=skipped,
    )

