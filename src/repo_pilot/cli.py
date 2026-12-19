from __future__ import annotations

import importlib
import sys

SUBCOMMANDS: dict[str, str] = {
    "guard": "repo_pilot.guard.cli",
    "digest": "repo_pilot.digest.cli",
    "pack": "repo_pilot.pack.cli",
}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("repo-pilot — Unified PR & codebase suite: context packing, diff risk scoring, and parallel review.")
        print("\nUsage:")
        for line in [
            f"  repopilot guard      -> from repo-guard",
            f"  repopilot digest     -> from diff-digest",
            f"  repopilot pack       -> from context-pack",
        ]:
            print(line)
        print(f"\nRun `repopilot <subcommand> --help` for subcommand flags.")
        return 0

    sub = sys.argv[1]
    if sub not in SUBCOMMANDS:
        print(f"Unknown subcommand: {sub}. Available: {', '.join(SUBCOMMANDS)}")
        return 2

    mod = importlib.import_module(SUBCOMMANDS[sub])
    sys.argv = [f"repopilot {sub}", *sys.argv[2:]]
    result = mod.main()
    return int(result) if isinstance(result, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
