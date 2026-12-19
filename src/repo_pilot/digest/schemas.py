from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "feature",
    "bugfix",
    "security",
    "config",
    "test",
    "docs",
    "refactor",
]


class FileChange(BaseModel):
    path: str
    added: int = 0
    removed: int = 0
    category: Category = "refactor"
    flags: list[str] = Field(default_factory=list)


class DigestReport(BaseModel):
    total_files: int
    total_added: int
    total_removed: int
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    has_test_changes: bool
    summary: str
    warnings: list[str] = Field(default_factory=list)
    files: list[FileChange] = Field(default_factory=list)
    markdown: str = ""

