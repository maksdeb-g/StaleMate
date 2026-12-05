"""Tests for reproducible held-out evaluation."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from stalemate.evaluate import (
    case_metrics, confusion, errors_for, load_split, run_evaluation,
    section_metrics,
)


class EvaluationMetricTests(unittest.TestCase):
    def test_confusion_counts_use_the_complete_fixed_universe(self):
        universe = {"a", "b", "c", "d"}
        self.assertEqual(
            confusion({"a", "b"}, {"a", "c"}, universe),
            {"tp": 1, "fp": 1, "fn": 1, "tn": 1},
        )

    def test_section_metrics_include_every_case_section(self):
        universe = {"a", "b", "c"}
        predictions = {"one": {"a", "b"}, "two": set()}
        truth = {"one": {"a"}, "two": {"c"}}
        result = section_metrics(predictions, truth, universe)
        self.assertEqual(
            (result["tp"], result["fp"], result["fn"], result["tn"]),
            (1, 1, 1, 3),
        )
        self.assertEqual(result["observations"], 6)
        self.assertEqual(result["observations"], result["case_count"] * result["section_universe_size"])
        self.assertFalse(result["per_case"]["one"]["exact_match"])

    def test_review_candidates_are_separate_from_confirmed_stale_predictions(self):
        universe = {"stale", "review", "clean"}
        truth = {"case": {"stale"}}
        confirmed = {"case": {"stale"}}
        review_inclusive = {"case": {"stale", "review"}}
        primary = section_metrics(confirmed, truth, universe)
        inclusive = section_metrics(review_inclusive, truth, universe)
        self.assertEqual((primary["tp"], primary["fp"]), (1, 0))
        self.assertEqual((inclusive["tp"], inclusive["fp"]), (1, 1))

    def test_zero_denominators_return_zero_rates(self):
        result = section_metrics({"case": set()}, {"case": set()}, {"a", "b"})
        self.assertEqual(result["precision"], 0.0)
        self.assertEqual(result["recall"], 0.0)
        self.assertEqual(result["false_positive_rate"], 0.0)

    def test_case_level_metrics(self):
        truth = {"positive": {"a"}, "negative": set()}
        result = case_metrics({"positive": True, "negative": True}, truth)
        self.assertEqual((result["tp"], result["fp"], result["fn"], result["tn"]), (1, 1, 0, 0))

    def test_predictions_outside_universe_are_rejected(self):
        with self.assertRaises(ValueError):
            confusion({"unknown"}, set(), {"known"})

    def test_error_analysis_preserves_case_and_section(self):
        truth = {"case": {"actual"}}
        predictions = {"case": {"wrong"}}
        reports = {"case": {"decisions": [{"section_id": "wrong", "classification": "review"}]}}
        errors = errors_for("baseline", predictions, truth, reports)
        self.assertEqual({item["error"] for item in errors}, {"false_positive", "false_negative"})
        false_positive = next(item for item in errors if item["error"] == "false_positive")
        self.assertEqual(false_positive["section_id"], "wrong")
        self.assertEqual(false_positive["evidence"]["classification"], "review")


class EvaluationDatasetTests(unittest.TestCase):
    def test_fixed_split_has_eight_development_and_seven_held_out(self):
        root = Path(__file__).resolve().parents[1] / "testbed"
        development, held_out = load_split(root)
        self.assertEqual(len(development), 8)
        self.assertEqual(len(held_out), 7)
        self.assertFalse(set(development) & set(held_out))

    def test_split_rejects_overlap_and_incomplete_coverage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "cases" / "case_a").mkdir(parents=True)
            (root / "cases" / "case_b").mkdir()
            (root / "split.json").write_text(
                json.dumps({"development": ["case_a"] * 8, "held_out": ["case_a", "case_b", "case_b", "case_b", "case_b", "case_b", "case_b"]}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_split(root)

    def test_full_held_out_run_writes_all_artifacts(self):
        root = Path(__file__).resolve().parents[1] / "testbed"
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "evaluation"
            metrics = run_evaluation(root, output)
            self.assertEqual(metrics["held_out_case_count"], 7)
            self.assertEqual(metrics["development_case_count"], 8)
            self.assertEqual(metrics["section_level"]["baseline"]["observations"],
                             7 * metrics["section_universe_size"])
            for name in ("predictions.json", "metrics.json", "metrics.csv",
                         "error_analysis.json", "results.md"):
                self.assertTrue((output / name).is_file(), name)
            saved = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, metrics)
            predictions = json.loads((output / "predictions.json").read_text(encoding="utf-8"))
            self.assertEqual(set(predictions["evaluation_cases"]), set(metrics["held_out_case_ids"]))
            with (output / "metrics.csv").open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            case_rows = [row for row in rows if row["scope"] == "case"]
            self.assertEqual(len(case_rows), 7 * 3)
            self.assertIn("actual_positive_sections", case_rows[0])
            self.assertIn("predicted_positive_sections", case_rows[0])


if __name__ == "__main__":
    unittest.main()
