"""Tests for the exact-identifier baseline and section-level evaluator."""
import json
import tempfile
import unittest
from pathlib import Path

from stalemate.baseline import (
    evaluate_predictions,
    identifiers_from_changes,
    index_markdown_sections,
    search_sections,
    tokenize_identifiers,
    run_baseline,
)


class IdentifierBaselineTests(unittest.TestCase):
    def test_normalizes_case_underscores_and_punctuation(self):
        self.assertEqual(
            tokenize_identifiers("requestTimeout / CACHE_ttl"),
            {"request", "timeout", "cache", "ttl"},
        )
        self.assertEqual(tokenize_identifiers("base_url"), {"base", "url"})

    def test_indexes_level_two_sections_without_document_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "guide.md").write_text(
                "# Document title\nintro words\n\n## Timeouts\nUse request_timeout.\n\n## Retries\nRetry requests.\n",
                encoding="utf-8",
            )
            sections = index_markdown_sections(docs)
        self.assertEqual([item["section_id"] for item in sections], [
            "docs/guide.md#Timeouts", "docs/guide.md#Retries"
        ])
        self.assertNotIn("Document title", sections[0]["text"])
        self.assertNotIn("intro", sections[0]["text"])

    def test_exact_search_is_case_insensitive_and_returns_evidence(self):
        sections = [{
            "section_id": "docs/usage.md#Timeouts",
            "text": "Timeouts\nPass REQUEST_TIMEOUT to change the waiting period.",
        }]
        results = search_sections(sections, {"request", "timeout", "retry"})
        self.assertEqual(results[0]["section_id"], "docs/usage.md#Timeouts")
        self.assertEqual(results[0]["matched_identifiers"], ["request", "timeout"])
        self.assertEqual(results[0]["score"], 2)

    def test_no_match_returns_no_candidates(self):
        sections = [{"section_id": "docs/usage.md#Retries", "text": "Retries\nTry again."}]
        self.assertEqual(search_sections(sections, {"verify", "nonce"}), [])

    def test_change_records_use_symbols_and_signature_values_not_ast_dump(self):
        changes = [{
            "symbol": "get.timeout->request_timeout",
            "old_value": {"kind": "positional", "default": "30"},
            "new_value": {"kind": "positional", "default": "60"},
        }]
        self.assertEqual(
            identifiers_from_changes(changes),
            {"get", "timeout", "request"},
        )

    def test_evaluator_uses_same_section_universe_for_each_case(self):
        universe = {"docs/a.md#A", "docs/a.md#B", "docs/b.md#C"}
        predictions = [
            {"case_id": "one", "predicted_section_ids": ["docs/a.md#A", "docs/a.md#B"]},
            {"case_id": "two", "predicted_section_ids": []},
        ]
        truth = {"one": ["docs/a.md#A"], "two": ["docs/b.md#C"]}
        metrics = evaluate_predictions(predictions, truth, universe)
        self.assertEqual((metrics["tp"], metrics["fp"], metrics["fn"], metrics["tn"]), (1, 1, 1, 3))
        self.assertEqual(metrics["section_universe_size"], 3)
        self.assertEqual(metrics["case_count"], 2)
        self.assertAlmostEqual(metrics["false_positive_rate"], 1 / 4)

    def test_full_fetchkit_dataset_writes_machine_readable_artifacts(self):
        repo_root = Path(__file__).resolve().parents[1]
        testbed = repo_root / "testbed"
        if not (testbed / "cases").exists():
            self.skipTest("FetchKit testbed is not present")
        with tempfile.TemporaryDirectory() as tmp:
            metrics = run_baseline(testbed, Path(tmp) / "baseline")
            predictions = json.loads((Path(tmp) / "baseline" / "predictions.json").read_text(encoding="utf-8"))
            saved_metrics = json.loads((Path(tmp) / "baseline" / "metrics.json").read_text(encoding="utf-8"))
        self.assertEqual(metrics["case_count"], 15)
        self.assertEqual(len(predictions), 15)
        self.assertEqual(saved_metrics, metrics)
        universe = set(metrics["section_universe"])
        for item in predictions:
            self.assertTrue(set(item["predicted_section_ids"]) <= universe)
            for candidate in item["candidates"]:
                self.assertTrue(candidate["matched_identifiers"])


if __name__ == "__main__":
    unittest.main()
