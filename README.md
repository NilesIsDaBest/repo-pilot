# repo-pilot

Unified PR & codebase suite: context packing, diff risk scoring, and parallel review.

## Included Tools
| Command | Module | Merged From |
| --- | --- | --- |
| `repopilot guard` | `repo_pilot.guard` | `repo-guard` |
| `repopilot digest` | `repo_pilot.digest` | `diff-digest` |
| `repopilot pack` | `repo_pilot.pack` | `context-pack` |

## Quick Start
```bash
pip install -e .
repopilot --help
repopilot guard --demo
pytest -v
```
