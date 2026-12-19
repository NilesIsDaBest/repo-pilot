from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from repo_pilot.guard.schemas import GeneratedRegressionTest, TestVerificationResult


def run_regression_test(
    files_content: dict[str, str],
    regression_test: GeneratedRegressionTest,
    timeout_seconds: int = 20,
) -> TestVerificationResult:
    """Execute generated pytest regression test in an isolated temp workspace."""
    with tempfile.TemporaryDirectory(prefix="repoguard_verify_") as tmp_dir:
        root = Path(tmp_dir)
        for rel_path, content in files_content.items():
            dest = (root / rel_path).resolve()
            if dest != root and root not in dest.parents:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

        test_path = root / Path(regression_test.test_filename).name
        test_path.write_text(regression_test.test_code, encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, "-m", "pytest", test_path.name, "-q"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        output = (proc.stdout + "\n" + proc.stderr).strip()
        return TestVerificationResult(
            test_filename=test_path.name,
            executed=True,
            exit_code=proc.returncode,
            output=output[-1500:],
        )
