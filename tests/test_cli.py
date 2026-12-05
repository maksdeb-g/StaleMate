"""Tests for the end-to-end StaleMate CLI."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stalemate.cli import analyze, main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.before = self.root / "before"
        self.after = self.root / "after"
        self.docs = self.root / "docs"
        (self.before / "src").mkdir(parents=True)
        (self.after / "src").mkdir(parents=True)
        self.docs.mkdir()
        (self.before / "src" / "client.py").write_text(
            "def fetch(timeout=30):\n    return timeout\n", encoding="utf-8"
        )
        (self.after / "src" / "client.py").write_text(
            "def fetch(timeout=60):\n    return timeout\n", encoding="utf-8"
        )
        (self.docs / "usage.md").write_text(
            "# Usage\n\n## Timeouts\n\nThe fetch function uses timeout=30 seconds.\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def test_analyze_runs_complete_pipeline_and_finds_stale_section(self):
        report = analyze(self.before, self.after, self.docs)
        self.assertEqual(report["summary"]["stale_count"], 1)
        self.assertEqual(report["summary"]["section_count"], 1)
        self.assertEqual(report["analysis"]["change_count"], 1)
        decision = report["decisions"][0]
        self.assertEqual(decision["classification"], "stale")
        self.assertTrue(decision["explanation"])

    def test_overlay_applies_partial_case_snapshot(self):
        partial = self.root / "partial-after"
        (partial / "src").mkdir(parents=True)
        (partial / "src" / "client.py").write_text(
            "def fetch(timeout=60):\n    return timeout\n", encoding="utf-8"
        )
        report = analyze(self.before, partial, self.docs, after_overlay=True)
        self.assertEqual(report["summary"]["stale_count"], 1)

    def test_json_configuration_change_is_included(self):
        (self.before / "config.json").write_text('{"timeout": 30}\n', encoding="utf-8")
        (self.after / "config.json").write_text('{"timeout": 60}\n', encoding="utf-8")
        report = analyze(self.before, self.after, self.docs)
        self.assertTrue(any(
            "configuration_value_change" in item["change_classification"]
            for item in report["decisions"]
            if item["classification"] == "stale"
        ))

    def test_configuration_key_rename_is_detected(self):
        (self.before / "config.json").write_text(
            '{"cache_ttl": 300, "timeout": 30}\\n', encoding="utf-8"
        )
        (self.after / "config.json").write_text(
            '{"cache_lifetime": 300, "timeout": 30}\\n', encoding="utf-8"
        )
        (self.docs / "config.md").write_text(
            "# Config\\n\\n## Cache settings\\n\\nThe cache_ttl option controls cache expiration.\\n",
            encoding="utf-8",
        )
        report = analyze(self.before, self.after, self.docs)
        stale = [
            item for item in report["decisions"]
            if item["classification"] == "stale"
        ]
        self.assertTrue(stale)
        self.assertIn("configuration_key_rename", stale[0]["change_classification"])

    def test_harmless_change_completes_without_stale_flags(self):
        (self.before / "src" / "client.py").write_text(
            "def fetch(timeout=30):\n    value = timeout\n    return value\n",
            encoding="utf-8",
        )
        (self.after / "src" / "client.py").write_text(
            "def fetch(timeout=30):\n    result = timeout\n    return result\n",
            encoding="utf-8",
        )
        report = analyze(self.before, self.after, self.docs)
        self.assertEqual(report["summary"]["stale_count"], 0)
        self.assertEqual(report["summary"]["not_stale_count"], 1)

    def test_empty_docs_directory_returns_invalid_input(self):
        empty_docs = self.root / "empty-docs"
        empty_docs.mkdir()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(self.before), "--after", str(self.after),
                "--docs", str(empty_docs),
            ])
        self.assertEqual(code, 2)
        self.assertIn("No supported files", stderr.getvalue())

    def test_internal_processing_failure_returns_one(self):
        stderr = io.StringIO()
        with patch("stalemate.cli.analyze", side_effect=RuntimeError("unexpected")):
            with contextlib.redirect_stderr(stderr):
                code = main([
                    "check", "--before", str(self.before), "--after", str(self.after),
                    "--docs", str(self.docs),
                ])
        self.assertEqual(code, 1)
        self.assertIn("internal error: RuntimeError", stderr.getvalue())

    def test_missing_path_returns_invalid_input_exit_code(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(self.root / "missing"),
                "--after", str(self.after), "--docs", str(self.docs),
            ])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", stderr.getvalue())

    def test_empty_directory_returns_actionable_error(self):
        empty = self.root / "empty"
        empty.mkdir()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(empty), "--after", str(self.after),
                "--docs", str(self.docs),
            ])
        self.assertEqual(code, 2)
        self.assertIn("No supported files", stderr.getvalue())

    def test_unsupported_only_source_files_return_actionable_error(self):
        unsupported = self.root / "unsupported"
        unsupported.mkdir()
        (unsupported / "notes.txt").write_text("not source", encoding="utf-8")
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(unsupported), "--after", str(self.after),
                "--docs", str(self.docs),
            ])
        self.assertEqual(code, 2)
        self.assertIn(".json, .py", stderr.getvalue())

    def test_json_output_and_report_artifacts(self):
        output = self.root / "custom-results"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main([
                "check", "--before", str(self.before), "--after", str(self.after),
                "--docs", str(self.docs), "--format", "json",
                "--output-dir", str(output),
            ])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout.getvalue())
        self.assertEqual(parsed["summary"]["stale_count"], 1)
        self.assertTrue((output / "evidence_report.json").is_file())
        self.assertTrue((output / "evidence_report.txt").is_file())

    def test_syntax_error_returns_invalid_input_exit_code(self):
        (self.after / "src" / "client.py").write_text("def broken(:\n", encoding="utf-8")
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(self.before), "--after", str(self.after),
                "--docs", str(self.docs),
            ])
        self.assertEqual(code, 2)
        self.assertIn("SyntaxError", stderr.getvalue())

    def test_invalid_threshold_returns_invalid_input_exit_code(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main([
                "check", "--before", str(self.before), "--after", str(self.after),
                "--docs", str(self.docs), "--threshold", "2",
            ])
        self.assertEqual(code, 2)
        self.assertIn("between 0.0 and 1.0", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
