"""Build deterministic, auditable evidence reports for hybrid decisions."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from stalemate.baseline import index_markdown_sections, tokenize_identifiers
from stalemate.retrieval import change_to_query, tokenize_text

_EVIDENCE_MEANINGS = {
    "rule": "A deterministic rule matched a documented symbol or contract in this section.",
    "suppressed": "A harmless-change rule took precedence over weaker lexical evidence.",
    "retrieval": "Lexical evidence suggests relevance but does not establish that documentation is stale.",
    "none": "No applicable rule or lexical evidence was found.",
}
_CONFIDENCE_MEANINGS = {
    "high": "A deterministic rule matched or suppressed this change; this is not a calibrated probability.",
    "low": "The section is a review candidate based on lexical evidence only.",
    "none": "No supporting evidence was found.",
}


def _safe_value(value: Any) -> Any:
    """Keep useful before/after values while excluding large AST implementation dumps."""
    if isinstance(value, dict):
        return {
            key: _safe_value(value[key])
            for key in sorted(value)
            if key not in {"body", "signature", "rename_eligible"}
        }
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in value]
    if isinstance(value, str) and len(value) > 500:
        return value[:497] + "..."
    return value


def _related_change_indices(
    decision: dict[str, Any], changes: list[dict[str, Any]]
) -> list[int]:
    indices: set[int] = set()
    for item in decision.get("rule_evidence") or []:
        index = item.get("change_index")
        if isinstance(index, int) and 0 <= index < len(changes):
            indices.add(index)

    retrieval = decision.get("retrieval_evidence")
    if isinstance(retrieval, dict):
        index = retrieval.get("change_index")
        if isinstance(index, int) and 0 <= index < len(changes):
            indices.add(index)

    baseline = decision.get("baseline_evidence")
    if isinstance(baseline, dict):
        matched = set(baseline.get("matched_identifiers") or [])
        if matched:
            for index, change in enumerate(changes):
                query_terms = set(tokenize_text(change_to_query(change)))
                if matched & query_terms:
                    indices.add(index)

    return sorted(indices)


def _change_detail(index: int, change: dict[str, Any]) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "change_index": index,
        "file_path": change.get("file_path"),
        "symbol": change.get("symbol"),
        "change_type": change.get("change_type"),
    }
    config_key = change.get("key") or change.get("config_key")
    if config_key is not None:
        detail["config_key"] = config_key
    if change.get("old_value") is not None:
        detail["before"] = _safe_value(change["old_value"])
    if change.get("new_value") is not None:
        detail["after"] = _safe_value(change["new_value"])

    locations = {}
    if isinstance(change.get("line_before"), int):
        locations["before_line"] = change["line_before"]
    if isinstance(change.get("line_after"), int):
        locations["after_line"] = change["line_after"]
    if locations:
        detail["source_locations"] = locations

    metadata = change.get("metadata")
    if isinstance(metadata, dict) and metadata:
        detail["metadata"] = _safe_value(metadata)
    return detail


def _documentation_evidence(
    section: dict[str, str], decision: dict[str, Any]
) -> dict[str, Any]:
    terms: set[str] = set()
    for item in decision.get("rule_evidence") or []:
        terms.update(str(term) for term in item.get("matched_terms") or [])
    baseline = decision.get("baseline_evidence")
    if isinstance(baseline, dict):
        terms.update(str(term) for term in baseline.get("matched_identifiers") or [])
    retrieval = decision.get("retrieval_evidence")
    if isinstance(retrieval, dict):
        terms.update(str(term) for term in retrieval.get("matched_terms") or [])

    content = section.get("text", "")
    matched_terms: list[str] = []
    excerpts: list[str] = []
    for term in sorted(terms, key=lambda value: (value.casefold(), value)):
        if not term:
            continue
        match = re.search(
            rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])",
            content,
            flags=re.IGNORECASE,
        )
        if match is None:
            continue
        matched_terms.append(term)
        start = max(0, match.start() - 70)
        end = min(len(content), match.end() + 90)
        excerpt = " ".join(content[start:end].split())
        if excerpt and excerpt not in excerpts:
            excerpts.append(excerpt)

    return {
        "section_heading": section.get("heading", ""),
        "matched_terms": matched_terms,
        "excerpts": excerpts[:5],
    }


def build_evidence_report(
    sections: list[dict[str, str]],
    changes: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Enrich hybrid decisions with the exact source changes and documentation evidence."""
    section_by_id = {item["section_id"]: item for item in sections}
    enriched: list[dict[str, Any]] = []

    for decision in sorted(decisions, key=lambda item: item["section_id"]):
        section_id = decision["section_id"]
        section = section_by_id.get(section_id, {})
        classification = decision.get("classification", "not_stale")
        rationale = str(decision.get("rationale") or "").strip()
        if not rationale:
            rationale = {
                "stale": "An explicit rule matched documented content.",
                "review": "Lexical evidence suggests this section should be reviewed.",
                "not_stale": "No applicable evidence indicates stale documentation.",
            }.get(classification, "No explanation was provided by the decision engine.")

        evidence_level = decision.get("evidence_level", "none")
        confidence = decision.get("confidence", "none")
        indices = _related_change_indices(decision, changes)
        enriched.append({
            "section_id": section_id,
            "classification": classification,
            "flag": bool(decision.get("flag", False)),
            "change_classification": sorted({
                str(changes[index].get("change_type", "unknown"))
                for index in indices
            }),
            "explanation": rationale,
            "confidence": confidence,
            "confidence_meaning": _CONFIDENCE_MEANINGS.get(
                confidence, "Confidence label supplied by the decision engine."
            ),
            "evidence_level": evidence_level,
            "evidence_level_meaning": _EVIDENCE_MEANINGS.get(
                evidence_level, "Evidence level supplied by the decision engine."
            ),
            "related_changes": [
                _change_detail(index, changes[index]) for index in indices
            ],
            "applied_rules": [
                {
                    "rule_id": item.get("rule_id"),
                    "action": item.get("action"),
                    "confidence": item.get("confidence"),
                    "reason": item.get("reason"),
                    "matched_terms": sorted(item.get("matched_terms") or []),
                }
                for item in decision.get("rule_evidence") or []
            ],
            "baseline_evidence": decision.get("baseline_evidence"),
            "retrieval_evidence": decision.get("retrieval_evidence"),
            "documentation_evidence": _documentation_evidence(section, decision),
        })

    counts = {
        "stale": sum(item["classification"] == "stale" for item in enriched),
        "review": sum(item["classification"] == "review" for item in enriched),
        "not_stale": sum(item["classification"] == "not_stale" for item in enriched),
    }
    return {
        "schema_version": 1,
        "summary": {
            "section_count": len(enriched),
            "stale_count": counts["stale"],
            "review_count": counts["review"],
            "not_stale_count": counts["not_stale"],
            "candidate_count": counts["stale"] + counts["review"],
        },
        "decisions": enriched,
    }


def _display_value(value: Any, limit: int = 180) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return rendered if len(rendered) <= limit else rendered[: limit - 3] + "..."


def render_text_report(report: dict[str, Any]) -> str:
    """Render a concise terminal report; JSON retains the complete evidence trace."""
    summary = report["summary"]
    lines = [
        "StaleMate Evidence Report",
        "=" * 25,
        (
            f"Sections: {summary['section_count']} | "
            f"Stale: {summary['stale_count']} | "
            f"Review: {summary['review_count']} | "
            f"Not stale: {summary['not_stale_count']}"
        ),
    ]
    candidates = [
        item for item in report["decisions"]
        if item["classification"] in {"stale", "review"}
    ]
    if not candidates:
        lines.extend(["", "No stale sections or review candidates were identified."])

    for item in candidates:
        label = "STALE" if item["classification"] == "stale" else "REVIEW"
        lines.extend(["", f"[{label}] {item['section_id']}"])
        lines.append(f"  Explanation: {item['explanation']}")
        if item["applied_rules"]:
            rules = ", ".join(
                str(rule.get("rule_id")) for rule in item["applied_rules"]
            )
            lines.append(f"  Rules: {rules}")
        for change in item["related_changes"]:
            lines.append(
                "  Change: "
                f"{change.get('change_type')} — "
                f"{change.get('file_path') or 'unknown file'} — "
                f"{change.get('symbol') or change.get('config_key') or 'unknown symbol'}"
            )
            locations = change.get("source_locations", {})
            if locations:
                parts = [
                    f"{key.replace('_', ' ')} {value}"
                    for key, value in sorted(locations.items())
                ]
                lines.append(f"    Source: {', '.join(parts)}")
            if "before" in change:
                lines.append(f"    Before: {_display_value(change['before'])}")
            if "after" in change:
                lines.append(f"    After: {_display_value(change['after'])}")
        doc_evidence = item["documentation_evidence"]
        if doc_evidence["matched_terms"]:
            lines.append(
                "  Matched documentation terms: "
                + ", ".join(doc_evidence["matched_terms"])
            )
        for excerpt in doc_evidence["excerpts"][:2]:
            lines.append(f"  Documentation: {excerpt}")
        retrieval = item.get("retrieval_evidence")
        if isinstance(retrieval, dict):
            lines.append(
                f"  TF-IDF score: {retrieval.get('score', 0.0):.4f}"
            )

    return "\n".join(lines) + "\n"


def write_report_files(
    report: dict[str, Any], json_output: str | Path, text_output: str | Path
) -> None:
    json_path = Path(json_output)
    text_path = Path(text_output)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    text_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    text_path.write_text(render_text_report(report), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create an auditable report from StaleMate hybrid decisions."
    )
    parser.add_argument("--changes", type=Path, required=True)
    parser.add_argument(
        "--decisions", type=Path, default=Path("results/hybrid/decisions.json")
    )
    parser.add_argument("--docs", type=Path, default=Path("testbed/base/docs"))
    parser.add_argument(
        "--json-output", type=Path,
        default=Path("results/hybrid/evidence_report.json"),
    )
    parser.add_argument(
        "--text-output", type=Path,
        default=Path("results/hybrid/evidence_report.txt"),
    )
    args = parser.parse_args()

    changes = json.loads(args.changes.read_text(encoding="utf-8"))
    decisions_data = json.loads(args.decisions.read_text(encoding="utf-8"))
    if not isinstance(changes, list):
        raise ValueError("--changes must contain a JSON list of change records")
    if not isinstance(decisions_data, dict) or not isinstance(
        decisions_data.get("decisions"), list
    ):
        raise ValueError("--decisions must contain a hybrid result with a decisions list")

    sections = index_markdown_sections(args.docs)
    report = build_evidence_report(sections, changes, decisions_data["decisions"])
    write_report_files(report, args.json_output, args.text_output)
    print(render_text_report(report), end="")
    print(f"JSON report: {args.json_output}")
    print(f"Text report: {args.text_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
