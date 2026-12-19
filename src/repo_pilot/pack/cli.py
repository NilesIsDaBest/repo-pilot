from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.table import Table

from repo_pilot.pack.packer import pack_repository


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="contextpack",
        description="ContextPack: Token-budgeted repo context packer for LLM agents.",
    )
    parser.add_argument("target", nargs="?", default=".", help="Repository directory to pack.")
    parser.add_argument("--query", default="", help="Task query used to rank files by relevance.")
    parser.add_argument("--budget", type=int, default=3000, help="Maximum token budget.")
    parser.add_argument("--out", default="packed_context.md", help="Output Markdown path.")
    args = parser.parse_args()

    packed = pack_repository(Path(args.target), query=args.query, token_budget=args.budget)
    Path(args.out).write_text(packed.to_markdown(), encoding="utf-8")

    console = Console()
    table = Table(title=f"ContextPack ({packed.packed_tokens}/{packed.token_budget} tokens, saved {packed.savings_pct:.1f}%)")
    table.add_column("File", style="cyan")
    table.add_column("Score", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("Truncated", justify="center")

    for f in packed.files:
        table.add_row(f.path, f"{f.score:.1f}", str(f.tokens), "yes" if f.truncated else "no")

    console.print(table)
    console.print(f"[green]Saved Markdown prompt to[/green] {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

