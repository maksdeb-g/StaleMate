"""Tests for TF-IDF documentation retrieval."""
import unittest

from stalemate.retrieval import (
    TfidfRetriever,
    change_to_query,
    retrieve_changes,
    tokenize_text,
)


class TfidfRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.sections = [
            {
                "section_id": "docs/usage.md#Timeouts",
                "text": "Timeouts\nSet request_timeout to control how long a request waits.",
            },
            {
                "section_id": "docs/usage.md#Retries",
                "text": "Retries\nConfigure retry attempts after a failed request.",
            },
            {
                "section_id": "docs/faq.md#Caching",
                "text": "Caching\nThe cache stores parsed responses.",
            },
        ]
        self.retriever = TfidfRetriever(self.sections)

    def test_tokenizes_case_camel_case_and_punctuation(self):
        self.assertEqual(
            tokenize_text("requestTimeout / CACHE_ttl"),
            ["request", "timeout", "cache", "ttl"],
        )

    def test_relevant_lexical_overlap_ranks_best_section_first(self):
        results = self.retriever.retrieve("request timeout waiting period")
        self.assertEqual(results[0]["section_id"], "docs/usage.md#Timeouts")
        self.assertGreater(results[0]["score"], results[-1]["score"])
        self.assertIn("timeout", results[0]["matched_terms"])
        self.assertTrue(results[0]["term_contributions"])

    def test_weak_or_missing_overlap_returns_no_candidates(self):
        self.assertEqual(self.retriever.retrieve("quantum spaceship"), [])
        weak = self.retriever.retrieve("request", threshold=0.99)
        self.assertEqual(weak, [])

    def test_empty_documents_are_skipped(self):
        retriever = TfidfRetriever([
            {"section_id": "docs/a.md#Empty", "text": ""},
            {"section_id": "docs/a.md#Useful", "text": "Configure request timeout."},
        ])
        results = retriever.retrieve("request timeout")
        self.assertEqual([item["section_id"] for item in results], ["docs/a.md#Useful"])

    def test_empty_query_returns_no_candidates(self):
        self.assertEqual(self.retriever.retrieve(""), [])
        self.assertEqual(self.retriever.retrieve("!!!"), [])

    def test_top_k_and_threshold_are_configurable(self):
        self.assertEqual(len(self.retriever.retrieve(
            "request retry timeout", top_k=1
        )), 1)
        self.assertEqual(self.retriever.retrieve(
            "request retry timeout", threshold=1.0
        ), [])

    def test_ties_are_broken_by_section_id(self):
        retriever = TfidfRetriever([
            {"section_id": "docs/z.md#Same", "text": "request timeout"},
            {"section_id": "docs/a.md#Same", "text": "request timeout"},
        ])
        results = retriever.retrieve("request timeout")
        self.assertEqual(
            [item["section_id"] for item in results],
            ["docs/a.md#Same", "docs/z.md#Same"],
        )
        self.assertEqual(results[0]["score"], results[1]["score"])

    def test_results_are_deterministic_and_contributions_sum_to_score(self):
        first = self.retriever.retrieve("request timeout request")
        second = self.retriever.retrieve("request timeout request")
        self.assertEqual(first, second)
        for result in first:
            self.assertAlmostEqual(
                sum(item["contribution"] for item in result["term_contributions"]),
                result["score"],
            )

    def test_change_query_uses_structured_context_not_ast_body_dump(self):
        change = {
            "file_path": "client.py",
            "symbol": "get.timeout",
            "change_type": "parameter_default_changed",
            "old_value": {"kind": "positional", "default": "30", "body": "huge ast dump"},
            "new_value": {"kind": "positional", "default": "60", "body": "another ast dump"},
        }
        query = change_to_query(change)
        self.assertIn("timeout", query)
        self.assertIn("parameter", query)
        self.assertNotIn("huge", query)
        self.assertNotIn("dump", query)

    def test_each_change_gets_its_own_retrieval_results(self):
        changes = [
            {
                "file_path": "client.py",
                "symbol": "get.timeout",
                "change_type": "parameter_default_changed",
                "old_value": {"default": "30"},
                "new_value": {"default": "60"},
            },
            {
                "file_path": "client.py",
                "symbol": "post.headers",
                "change_type": "parameter_added",
                "old_value": None,
                "new_value": {"kind": "keyword_only"},
            },
        ]
        results = retrieve_changes(self.sections, changes)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["change_index"], 0)
        self.assertEqual(results[1]["change_index"], 1)
        self.assertIn("candidates", results[0])

    def test_invalid_threshold_and_top_k_are_rejected(self):
        with self.assertRaises(ValueError):
            self.retriever.retrieve("timeout", threshold=1.1)
        with self.assertRaises(ValueError):
            self.retriever.retrieve("timeout", top_k=0)


if __name__ == "__main__":
    unittest.main()
