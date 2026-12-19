from __future__ import annotations

from pathlib import Path

from repo_pilot.pack.packer import pack_repository


def test_pack_repository_ranks_relevant_files_and_respects_budget(tmp_path: Path) -> None:
    (tmp_path / "auth.py").write_text("def verify_token(tok: str) -> bool:\n    return bool(tok)\n" * 5, encoding="utf-8")
    (tmp_path / "unrelated.py").write_text("def draw_circle(r: float) -> float:\n    return 3.14 * r * r\n" * 30, encoding="utf-8")

    packed = pack_repository(tmp_path, query="verify_token auth", token_budget=250)
    assert packed.files
    assert packed.files[0].path == "auth.py"
    assert packed.packed_tokens <= 260
    assert packed.savings_pct > 0.0
    md = packed.to_markdown()
    assert "## `auth.py`" in md

