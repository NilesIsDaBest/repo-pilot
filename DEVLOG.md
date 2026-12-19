# Devlog — repo-pilot

## 2026-12-19 — v0.1.0
- Consolidated `repo-guard`, `diff-digest`, `context-pack` into a single unified package `repo-pilot` with CLI `repopilot`.
- Namespaced each module under `repo_pilot.*` to avoid import collisions with standalone installs.
- Migrated all unit tests into a combined `tests/` suite.
