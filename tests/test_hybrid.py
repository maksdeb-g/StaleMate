"""Tests for rule-based and hybrid stale-documentation decisions."""
import unittest

from stalemate.hybrid import decide_sections, run_hybrid


def section(section_id, text):
    heading = section_id.split("#", 1)[-1]
    return {"section_id": section_id, "heading": heading, "text": text}


class HybridDecisionTests(unittest.TestCase):
    def setUp(self):
        self.sections = [
            section("docs/usage.md#Timeouts",
                    "The get function waits 30 seconds by default. Pass timeout to change it."),
            section("docs/usage.md#Retries",
                    "The get function retries 3 times by default when a request fails. Pass retries to change it."),
            section("docs/usage.md#Caching responses",
                    "Use cache_get(key, ttl=300) to look up a cached value."),
            section("docs/usage.md#Sending data with POST",
                    "Use the post function to send information to an API. post(url, data, timeout=30)."),
            section("docs/config.md#cache_ttl",
                    "The cache_ttl key determines how long cached values remain valid."),
            section("docs/config.md#base_url",
                    "The base_url key specifies the default API host."),
            section("docs/faq.md#General",
                    "General request information and API behavior."),
        ]

    def test_parameter_rename_flags_only_section_that_mentions_parameter(self):
        changes = [{
            "symbol": "get.timeout->wait_timeout",
            "change_type": "parameter_renamed",
            "old_value": {"default": "30"},
            "new_value": {"default": "30"},
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/usage.md#Timeouts"])

    def test_documented_function_removal_flags_caching_section(self):
        changes = [{
            "symbol": "cache_get",
            "change_type": "function_removed",
            "old_value": "cache_get",
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/usage.md#Caching responses"])

    def test_documented_default_change_flags_matching_parameter_section(self):
        changes = [{
            "symbol": "get.retries",
            "change_type": "parameter_default_changed",
            "old_value": {"default": "3"},
            "new_value": {"default": "5"},
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/usage.md#Retries"])

    def test_required_parameter_addition_uses_documented_function(self):
        changes = [{
            "symbol": "post.headers",
            "change_type": "parameter_added",
            "old_value": None,
            "new_value": {"kind": "positional", "default": None},
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/usage.md#Sending data with POST"])

    def test_configuration_key_rename_matches_config_documentation(self):
        changes = [{
            "symbol": "cache_ttl",
            "change_type": "configuration_key_rename",
            "key": "cache_ttl",
            "old_key": "cache_ttl",
            "new_key": "cache_duration",
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/config.md#cache_ttl"])

    def test_configuration_value_change_matches_config_documentation(self):
        changes = [{
            "symbol": "base_url",
            "change_type": "configuration_value_change",
            "key": "base_url",
            "old_value": "https://api.example.com",
            "new_value": "https://api.fetchkit.dev",
        }]
        decisions = decide_sections(self.sections, changes)
        flagged = [item["section_id"] for item in decisions if item["flag"]]
        self.assertEqual(flagged, ["docs/config.md#base_url"])

    def test_harmless_local_docstring_and_comment_changes_do_not_flag(self):
        changes = [
            {"symbol": "timeout", "change_type": "local_variable_renamed"},
            {"symbol": "get", "change_type": "docstring_only_change"},
            {"symbol": "post", "change_type": "comment_only_changed"},
        ]
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/usage.md#Timeouts",
                "score": 0.9,
                "matched_terms": ["timeout"],
            }],
        }]
        decisions = decide_sections(
            self.sections, changes, retrieval_results=retrieval
        )
        self.assertFalse(any(item["flag"] for item in decisions))
        self.assertEqual(
            next(item for item in decisions if item["section_id"] == "docs/usage.md#Timeouts")["classification"],
            "not_stale",
        )

    def test_optional_parameter_addition_is_suppressed(self):
        changes = [{
            "symbol": "get.verify",
            "change_type": "parameter_added",
            "new_value": {"kind": "keyword_only", "default": "True"},
        }]
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/usage.md#Timeouts",
                "score": 0.8,
                "matched_terms": ["get"],
            }],
        }]
        decisions = decide_sections(
            self.sections, changes, retrieval_results=retrieval
        )
        self.assertFalse(any(item["flag"] for item in decisions))
        self.assertEqual(
            next(item for item in decisions if item["section_id"] == "docs/usage.md#Timeouts")["classification"],
            "not_stale",
        )

    def test_private_helper_rename_is_suppressed(self):
        changes = [{
            "symbol": "_normalize_url",
            "change_type": "function_renamed",
            "old_value": "_normalize_url",
            "new_value": "_build_url",
        }]
        decisions = decide_sections(self.sections, changes)
        self.assertFalse(any(item["flag"] for item in decisions))
        self.assertTrue(all(
            item["classification"] == "not_stale" for item in decisions
        ))


    def test_private_removed_and_added_pair_is_suppressed(self):
        old_function = {
            "kind": "function",
            "body": "Return(value=Name(id='url'))",
            "signature": {"args": "arguments"},
        }
        new_function = {
            "kind": "function",
            "body": "Return(value=Name(id='url'))",
            "signature": {"args": "arguments"},
        }
        changes = [
            {"symbol": "_normalize_url", "change_type": "function_removed",
             "old_value": old_function},
            {"symbol": "_build_url", "change_type": "function_added",
             "new_value": new_function},
        ]
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/faq.md#General",
                "score": 0.95,
                "matched_terms": ["url"],
            }],
        }]
        decisions = decide_sections(
            self.sections, changes, retrieval_results=retrieval
        )
        self.assertFalse(any(item["flag"] for item in decisions))
        self.assertEqual(
            next(d for d in decisions if d["section_id"] == "docs/faq.md#General")["evidence_level"],
            "suppressed",
        )

    def test_retrieval_only_evidence_is_review_not_stale(self):
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/faq.md#General",
                "score": 0.72,
                "matched_terms": ["request", "api"],
            }],
        }]
        decisions = decide_sections(self.sections, [], retrieval_results=retrieval)
        item = next(d for d in decisions if d["section_id"] == "docs/faq.md#General")
        self.assertEqual(item["classification"], "review")
        self.assertFalse(item["flag"])
        self.assertEqual(item["evidence_level"], "retrieval")

    def test_harmless_rule_takes_precedence_over_retrieval_and_baseline(self):
        changes = [{"symbol": "local", "change_type": "local_variable_renamed"}]
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/faq.md#General",
                "score": 0.99,
                "matched_terms": ["api"],
            }],
        }]
        baseline = [{
            "section_id": "docs/faq.md#General",
            "score": 3,
            "matched_identifiers": ["api"],
        }]
        decisions = decide_sections(
            self.sections, changes, baseline, retrieval
        )
        item = next(d for d in decisions if d["section_id"] == "docs/faq.md#General")
        self.assertEqual(item["classification"], "not_stale")
        self.assertEqual(item["evidence_level"], "suppressed")

    def test_positive_rule_takes_precedence_over_harmless_evidence(self):
        changes = [
            {"symbol": "get.timeout", "change_type": "parameter_default_changed",
             "old_value": {"default": "30"}, "new_value": {"default": "60"}},
            {"symbol": "local", "change_type": "local_variable_renamed"},
        ]
        decisions = decide_sections(self.sections, changes)
        item = next(d for d in decisions if d["section_id"] == "docs/usage.md#Timeouts")
        self.assertEqual(item["classification"], "stale")
        self.assertTrue(item["flag"])

    def test_no_relevant_documentation_produces_not_stale(self):
        changes = [{
            "symbol": "unknown_api",
            "change_type": "function_removed",
            "old_value": "unknown_api",
        }]
        decisions = decide_sections(self.sections, changes)
        self.assertFalse(any(item["flag"] for item in decisions))
        self.assertTrue(all(item["classification"] == "not_stale" for item in decisions))


    def test_generic_token_fragment_does_not_match_unrelated_function(self):
        changes = [{
            "symbol": "unknown_api",
            "change_type": "function_removed",
            "old_value": "unknown_api",
        }]
        decisions = decide_sections(self.sections, changes)
        self.assertFalse(any(item["flag"] for item in decisions))

    def test_multiple_sections_can_be_flagged_for_one_change(self):
        sections = [
            section("docs/a.md#Timeout", "The get function timeout default is 30."),
            section("docs/b.md#Timeout details", "The get function timeout is configurable."),
        ]
        changes = [{
            "symbol": "get.timeout",
            "change_type": "parameter_default_changed",
            "old_value": {"default": "30"},
            "new_value": {"default": "60"},
        }]
        decisions = decide_sections(sections, changes)
        self.assertEqual(sum(item["flag"] for item in decisions), 2)

    def test_decisions_are_deterministic_and_include_trace(self):
        changes = [{
            "symbol": "get.timeout",
            "change_type": "parameter_default_changed",
            "old_value": {"default": "30"},
            "new_value": {"default": "60"},
        }]
        first = run_hybrid(self.sections, changes)
        second = run_hybrid(self.sections, changes)
        self.assertEqual(first, second)
        item = next(d for d in first["decisions"] if d["section_id"] == "docs/usage.md#Timeouts")
        self.assertEqual(item["rule_evidence"][0]["rule_id"], "documented_default_changed")
        self.assertIn("rationale", item)

    def test_retrieval_threshold_is_validated_and_respected(self):
        retrieval = [{
            "change_index": 0,
            "candidates": [{
                "section_id": "docs/faq.md#General",
                "score": 0.1,
                "matched_terms": ["api"],
            }],
        }]
        decisions = decide_sections(
            self.sections, [], retrieval_results=retrieval, retrieval_threshold=0.2
        )
        item = next(d for d in decisions if d["section_id"] == "docs/faq.md#General")
        self.assertEqual(item["classification"], "not_stale")
        with self.assertRaises(ValueError):
            decide_sections(self.sections, [], retrieval_threshold=1.1)


if __name__ == "__main__":
    unittest.main()
