from __future__ import annotations

from repo_pilot.digest.analyzer import analyze_diff


def test_detects_risky_patterns_and_missing_tests() -> None:
    diff = """diff --git a/src/auth/login.py b/src/auth/login.py
--- a/src/auth/login.py
+++ b/src/auth/login.py
@@ -1 +1,2 @@
-pass
+subprocess.run(cmd, shell=True)
"""
    report = analyze_diff(diff)
    assert report.total_files == 1
    assert report.has_test_changes is False
    assert report.risk_level in ("medium", "high")
    assert report.risk_score >= 50
    assert "subprocess_shell" in report.files[0].flags
    assert "## PR Digest" in report.markdown


def test_low_risk_docs_and_test_change() -> None:
    diff = """diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 # Title
+Added usage example.
diff --git a/tests/test_app.py b/tests/test_app.py
--- a/tests/test_app.py
+++ b/tests/test_app.py
@@ -1 +1,2 @@
 def test_ok():
+    assert True
"""
    report = analyze_diff(diff)
    assert report.total_files == 2
    assert report.has_test_changes is True
    assert report.risk_level == "low"
    assert report.warnings == []

