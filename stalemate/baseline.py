"""Exact-identifier documentation search baseline and dataset evaluator."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from stalemate.change_extractor import compare_snapshots

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_HEADING_RE = re.compile(r"^##[ \t]+(.+?)\s*$", re.MULTILINE)


def tokenize_identifiers(value: str) -> set[str]:
    """Normalize snake_case, camelCase, punctuation, and case into identifier tokens."""
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return {token.casefold() for token in _TOKEN_RE.findall(value)}


def index_markdown_sections(docs_root: str | Path) -> list[dict[str, str]]:
    """Index level-two Markdown sections; document title/front matter are excluded."""
    sections: list[dict[str, str]] = []
    for path in sorted(Path(docs_root).glob("*.md")):
        content = path.read_text(encoding="utf-8")
        matches = list(_HEADING_RE.finditer(content))
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
            heading = match.group(1).strip()
            body = content[match.end():end].strip()
            section_id = f"docs/{path.name}#{heading}"
            sections.append({
                "section_id": section_id,
                "file_path": f"docs/{path.name}",
                "heading": heading,
                "text": f"{heading}\n{body}".strip(),
            })
    return sections


def _collect_value_identifiers(value: Any, output: set[str], allowed_fields: set[str] | None = None) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if allowed_fields is None or key in allowed_fields:
                _collect_value_identifiers(child, output)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _collect_value_identifiers(child, output)
    elif isinstance(value, str):
        output.update(tokenize_identifiers(value))


def identifiers_from_changes(changes: list[dict[str, Any]]) -> set[str]:
    """Extract names and changed signature/configuration values, not AST body dumps."""
    identifiers: set[str] = set()
    useful_fields = {"args", "returns", "value", "annotation", "default"}
    for change in changes:
        identifiers.update(tokenize_identifiers(str(change.get("symbol", ""))))
        _collect_value_identifiers(change.get("old_value"), identifiers, useful_fields)
        _collect_value_identifiers(change.get("new_value"), identifiers, useful_fields)
    return identifiers


def _json_change_identifiers(before_file: Path, after_file: Path) -> set[str]:
    """Collect changed JSON keys and scalar values, including renamed keys."""
    try:
        before = json.loads(before_file.read_text(encoding="utf-8"))
        after = json.loads(after_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return set()
    identifiers: set[str] = set()

    def compare(old: Any, new: Any) -> None:
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(set(old) | set(new)):
                if key not in old:
                    identifiers.update(tokenize_identifiers(str(key)))
                    _collect_value_identifiers(new[key], identifiers)
                elif key not in new:
                    identifiers.update(tokenize_identifiers(str(key)))
                    _collect_value_identifiers(old[key], identifiers)
                elif old[key] != new[key]:
                    identifiers.update(tokenize_identifiers(str(key)))
                    compare(old[key], new[key])
        elif isinstance(old, list) and isinstance(new, list):
            for old_item, new_item in zip(old, new):
                compare(old_item, new_item)
            for item in old[len(new):]:
                _collect_value_identifiers(item, identifiers)
            for item in new[len(old):]:
                _collect_value_identifiers(item, identifiers)
        elif old != new:
            if isinstance(old, str):
                identifiers.update(tokenize_identifiers(old))
            if isinstance(new, str):
                identifiers.update(tokenize_identifiers(new))

    compare(before, after)
    return identifiers


def search_sections(sections: list[dict[str, str]], identifiers: set[str]) -> list[dict[str, Any]]:
    """Return exact token-overlap candidates ranked by unique matched identifier count."""
    candidates = []
    for section in sections:
        matched = sorted(identifiers & tokenize_identifiers(section["text"]))
        if matched:
            candidates.append({
                "section_id": section["section_id"],
                "score": len(matched),
                "matched_identifiers": matched,
            })
    return sorted(candidates, key=lambda item: (-item["score"], item["section_id"]))


def _case_identifiers(testbed: Path, case_dir: Path) -> set[str]:
    base = testbed / "base"
    after = case_dir / "after"
    with tempfile.TemporaryDirectory(prefix="stalemate-case-") as temporary:
        merged_src = Path(temporary) / "src"
        shutil.copytree(base / "src", merged_src)
        case_src = after / "src"
        if case_src.exists():
            shutil.copytree(case_src, merged_src, dirs_exist_ok=True)
        result = compare_snapshots(base / "src", merged_src)
    identifiers = identifiers_from_changes(result["changes"])

    for changed_json in sorted(after.rglob("*.json")):
        relative = changed_json.relative_to(after)
        base_json = base / relative
        if base_json.is_file():
            identifiers.update(_json_change_identifiers(base_json, changed_json))
    return identifiers


def _rates(tp: int, fp: int, fn: int, tn: int) -> dict[str, float]:
    return {
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
    }


def evaluate_predictions(
    predictions: list[dict[str, Any]],
    ground_truth: dict[str, list[str]],
    section_universe: set[str],
) -> dict[str, Any]:
    """Evaluate section-level decisions against one fixed universe for every case."""
    totals = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    per_case: dict[str, Any] = {}
    for prediction in predictions:
        case_id = prediction["case_id"]
        predicted = set(prediction["predicted_section_ids"])
        actual = set(ground_truth[case_id])
        counts = {
            "tp": len(predicted & actual),
            "fp": len(predicted - actual),
            "fn": len(actual - predicted),
            "tn": len(section_universe - (predicted | actual)),
        }
        for key, value in counts.items():
            totals[key] += value
        per_case[case_id] = {
            **counts,
            **_rates(counts["tp"], counts["fp"], counts["fn"], counts["tn"]),
        }
    return {
        "evaluation_unit": "documentation section per dataset case",
        "section_universe": sorted(section_universe),
        "section_universe_size": len(section_universe),
        "case_count": len(predictions),
        **totals,
        **_rates(totals["tp"], totals["fp"], totals["fn"], totals["tn"]),
        "per_case": per_case,
    }


def run_baseline(testbed: str | Path, output: str | Path) -> dict[str, Any]:
    testbed = Path(testbed)
    output = Path(output)
    sections = index_markdown_sections(testbed / "base" / "docs")
    if not sections:
        raise ValueError(f"No level-two Markdown sections found under {testbed / 'base' / 'docs'}")
    section_universe = {section["section_id"] for section in sections}
    predictions: list[dict[str, Any]] = []
    ground_truth: dict[str, list[str]] = {}

    for case_dir in sorted(path for path in (testbed / "cases").iterdir() if path.is_dir()):
        labels = json.loads((case_dir / "labels.json").read_text(encoding="utf-8"))
        identifiers = _case_identifiers(testbed, case_dir)
        candidates = search_sections(sections, identifiers)
        predicted_ids = [candidate["section_id"] for candidate in candidates]
        predictions.append({
            "case_id": case_dir.name,
            "changed_identifiers": sorted(identifiers),
            "candidates": candidates,
            "predicted_section_ids": predicted_ids,
        })
        ground_truth[case_dir.name] = labels["stale_sections"]

    metrics = evaluate_predictions(predictions, ground_truth, section_universe)
    output.mkdir(parents=True, exist_ok=True)
    (output / "predictions.json").write_text(
        json.dumps(predictions, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="Run StaleMate's exact-identifier baseline.")
    parser.add_argument("--testbed", type=Path, default=Path("testbed"))
    parser.add_argument("--output", type=Path, default=Path("results/baseline"))
    args = parser.parse_args()
    metrics = run_baseline(args.testbed, args.output)
    print(
        f"Baseline complete: {metrics['case_count']} cases, "
        f"TP={metrics['tp']} FP={metrics['fp']} "
        f"FN={metrics['fn']} TN={metrics['tn']}"
    )
    print(
        f"Precision={metrics['precision']:.3f} "
        f"Recall={metrics['recall']:.3f} "
        f"FPR={metrics['false_positive_rate']:.3f}"
    )
    print(f"Artifacts written to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
