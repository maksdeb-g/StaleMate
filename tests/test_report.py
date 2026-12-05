"""Tests for deterministic evidence reports."""
import json
import tempfile
import unittest
from pathlib import Path

from stalemate.report import (
    build_evidence_report,
    render_text_report,
    write_report_files,
)


class EvidenceReportTests(unittest.TestCase):
    def setUp(self):
        self.sections = [
            {
                "section_id": "docs/usage.md#Timeouts",
                "file_path": "docs/usage.md",
                "heading": "Timeouts",
                "text": "Timeouts\nThe get function uses a timeout value of 30 seconds.",
            },
            {
                "section_id": "docs/faq.md#General",
                "file_path": "docs/faq.md",
                "heading": "General",
                "text": "General\nQuestions about API requests and responses.",
            },
            {
                "section_id": "docs/config.md#Retries",
                "file_path": "docs/config.md",
                "heading": "Retries",
                "text": "Retries\nThe retries setting controls repeated requests.",
            },
        ]
        self.changes = [
            {
                "file_path": "src/fetchkit/client.py",
                "symbol": "get.timeout",
                "change_type": "parameter_default_changed",
                "old_value": {"default": "30", "kind": "positional"},
                "new_value": {"default": "60", "kind": "positional"},
                "line_before": 18,
                "line_after": 18,
            },
            {
                "file_path": "src/fetchkit/config.py",
                "symbol": "retries",
                "change_type": "configuration_value_change",
                "key": "retries",
                "old_value": "3",
                "new_value": "5",
                "line_before": 7,
                "line_after": 7,
            },
        ]

    def test_stale_decision_includes_change_values_locations_and_doc_excerpt(self):
        decisions = [{
            "section_id": "docs/usage.md#Timeouts",
            "classification": "stale",
            "flag": True,
            "confidence": "high",
            "evidence_level": "rule",
            "rationale": "The section explicitly documents the changed timeout default.",
            "rule_evidence": [{
                "change_index": 0,
                "rule_id": "documented_default_changed",
                "action": "flag",
                "confidence": "high",
                "reason": "The section explicitly mentions the changed parameter.",
                "matched_terms": ["get", "timeout"],
            }],
            "baseline_evidence": None,
            "retrieval_evidence": None,
        }]
        report = build_evidence_report(self.sections, self.changes, decisions)
        item = report["decisions"][0]
        self.assertEqual(item["related_changes"][0]["file_path"], "src/fetchkit/client.py")
        self.assertEqual(item["related_changes"][0]["before"], {"default": "30", "kind": "positional"})
        self.assertEqual(item["related_changes"][0]["after"], {"default": "60", "kind": "positional"})
        self.assertEqual(item["related_changes"][0]["source_locations"]["before_line"], 18)
        self.assertIn("timeout", item["documentation_evidence"]["matched_terms"])
        self.assertTrue(item["documentation_evidence"]["excerpts"])
        self.assertTrue(item["explanation"])

    def test_retrieval_only_candidate_is_explained_as_review(self):
        decisions = [{
            "section_id": "docs/faq.md#General",
            "classification": "review",
            "flag": False,
            "confidence": "low",
            "evidence_level": "retrieval",
            "rationale": "Lexical retrieval suggests relevance but does not prove staleness.",
            "rule_evidence": [],
            "baseline_evidence": None,
            "retrieval_evidence": {
                "change_index": 1,
                "score": 0.42,
                "matched_terms": ["requests"],
            },
        }]
        report = build_evidence_report(self.sections, self.changes, decisions)
        item = report["decisions"][0]
        self.assertEqual(item["related_changes"][0]["symbol"], "retries")
        self.assertEqual(item["classification"], "review")
        self.assertIn("requests", item["documentation_evidence"]["matched_terms"])

    def test_baseline_evidence_links_matching_source_change(self):
        decisions = [{
            "section_id": "docs/config.md#Retries",
            "classification": "review",
            "flag": False,
            "confidence": "low",
            "evidence_level": "retrieval",
            "rationale": "Exact identifier overlap warrants review.",
            "rule_evidence": [],
            "baseline_evidence": {
                "score": 1,
                "matched_identifiers": ["retries"],
            },
            "retrieval_evidence": None,
        }]
        report = build_evidence_report(self.sections, self.changes, decisions)
        self.assertEqual(
            report["decisions"][0]["related_changes"][0]["change_type"],
            "configuration_value_change",
        )

    def test_report_includes_all_sections_and_counts(self):
        decisions = [
            {
                "section_id": "docs/usage.md#Timeouts",
                "classification": "stale",
                "flag": True,
                "confidence": "high",
                "evidence_level": "rule",
                "rationale": "Explicit match.",
                "rule_evidence": [{"change_index": 0, "rule_id": "rule", "action": "flag"}],
            },
            {
                "section_id": "docs/faq.md#General",
                "classification": "review",
                "flag": False,
                "confidence": "low",
                "evidence_level": "retrieval",
                "rationale": "Lexical candidate.",
                "rule_evidence": [],
                "retrieval_evidence": {"change_index": 1, "score": 0.4, "matched_terms": ["requests"]},
            },
            {
                "section_id": "docs/config.md#Retries",
                "classification": "not_stale",
                "flag": False,
                "confidence": "none",
                "evidence_level": "none",
                "rationale": "No evidence.",
                "rule_evidence": [],
            },
        ]
        report = build_evidence_report(self.sections, self.changes, decisions)
        self.assertEqual(report["summary"], {
            "section_count": 3,
            "stale_count": 1,
            "review_count": 1,
            "not_stale_count": 1,
            "candidate_count": 2,
        })

    def test_text_report_has_summary_and_explanations(self):
        decisions = [{
            "section_id": "docs/usage.md#Timeouts",
            "classification": "stale",
            "flag": True,
            "confidence": "high",
            "evidence_level": "rule",
            "rationale": "The section explicitly documents the changed timeout default.",
            "rule_evidence": [{
                "change_index": 0,
                "rule_id": "documented_default_changed",
                "action": "flag",
                "matched_terms": ["timeout"],
            }],
        }]
        report = build_evidence_report(self.sections, self.changes, decisions)
        rendered = render_text_report(report)
        self.assertIn("StaleMate Evidence Report", rendered)
        self.assertIn("Stale: 1", rendered)
        self.assertIn("The section explicitly documents", rendered)
        self.assertIn("src/fetchkit/client.py", rendered)

    def test_json_and_text_files_are_written_deterministically(self):
        decisions = [{
            "section_id": "docs/usage.md#Timeouts",
            "classification": "stale",
            "flag": True,
            "confidence": "high",
            "evidence_level": "rule",
            "rationale": "Explicit match.",
            "rule_evidence": [{"change_index": 0, "rule_id": "rule", "action": "flag"}],
        }]
        first = build_evidence_report(self.sections, self.changes, decisions)
        second = build_evidence_report(self.sections, self.changes, decisions)
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )
        with tempfile.TemporaryDirectory() as temporary:
            json_path = Path(temporary) / "nested" / "report.json"
            text_path = Path(temporary) / "nested" / "report.txt"
            write_report_files(first, json_path, text_path)
            self.assertEqual(json.loads(json_path.read_text(encoding="utf-8")), first)
            self.assertIn("StaleMate Evidence Report", text_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
