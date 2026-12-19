from __future__ import annotations

from pydantic import BaseModel, Field


class PackedFile(BaseModel):
    path: str
    score: float
    tokens: int
    symbols: list[str] = Field(default_factory=list)
    truncated: bool = False
    content: str


class PackedContext(BaseModel):
    root: str
    query: str
    token_budget: int
    total_repo_tokens: int
    packed_tokens: int
    savings_pct: float
    files: list[PackedFile] = Field(default_factory=list)
    skipped_files: int = 0

    def to_markdown(self) -> str:
        header = (
            f"# Packed Context\n\n"
            f"- Query: `{self.query or 'all'}`\n"
            f"- Tokens: **{self.packed_tokens} / {self.token_budget}** "
            f"(saved **{self.savings_pct:.1f}%** vs. {self.total_repo_tokens} repo tokens)\n\n"
        )
        sections = [
            f"## `{f.path}` (score={f.score:.2f}, tokens={f.tokens}"
            + (", truncated" if f.truncated else "")
            + f")\n\n```\n{f.content}\n```"
            for f in self.files
        ]
        return header + "\n\n".join(sections) + "\n"

