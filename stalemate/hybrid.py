"""Rule-based stale-documentation decisions with transparent retrieval evidence.

Similarity is a discovery signal, never sufficient proof that documentation is stale.
Explicit, section-matched change rules are required for a positive stale decision.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from stalemate.baseline import index_markdown_sections
from stalemate.retrieval import TfidfRetriever, change_to_query

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_HARMLESS_TYPES = {
    "local_variable_changed",
    "local_variable_renamed",
    "docstring_changed",
    "docstring_only_changed",
    "comment_changed",
    "comment_only_changed",
    "local_variable_only_changed",
    "docstring_only_change",
}


def _tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    text = str(value)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return {token.casefold() for token in _TOKEN_RE.findall(text)}


def _section_tokens(section: dict[str, str]) -> set[str]:
    return _tokens(section.get("heading", "") + " " + section.get("text", ""))



def _mentions_identifier(section: dict[str, str], identifier: str) -> bool:
    """Match a complete identifier, not a generic fragment such as api in unknown_api."""
    if not identifier:
        return False
    content = section.get("heading", "") + "\n" + section.get("text", "")
    return re.search(
        rf"(?<![A-Za-z0-9_]){re.escape(identifier)}(?![A-Za-z0-9_])",
        content,
        flags=re.IGNORECASE,
    ) is not None


def _change_names(change: dict[str, Any]) -> tuple[str, str, str]:
    symbol = str(change.get("symbol") or "")
    old_value = change.get("old_value")
    new_value = change.get("new_value")
    old_name = str(change.get("metadata", {}).get("old_name") or "")
    new_name = str(change.get("metadata", {}).get("new_name") or "")
    if isinstance(old_value, str):
        old_name = old_name or old_value
    if isinstance(new_value, str):
        new_name = new_name or new_value
    return symbol, old_name, new_name


def _function_and_parameter(symbol: str) -> tuple[str, str]:
    # Parameter records use "function.parameter"; rename records may append ->new.
    left = symbol.split("->", 1)[0]
    parts = left.split(".")
    if len(parts) >= 2:
        return parts[0], parts[-1]
    return left, ""


def _is_private_rename(change: dict[str, Any]) -> bool:
    change_type = str(change.get("change_type", ""))
    if "rename" not in change_type:
        return False
    symbol, old_name, new_name = _change_names(change)
    names = [symbol, old_name, new_name]
    if "->" in symbol:
        names.extend(symbol.split("->", 1))
    return any(
        part.rsplit(".", 1)[-1].startswith("_")
        for name in names if name
        for part in name.split(".")
    )



def _private_rename_pair_indices(changes: list[dict[str, Any]]) -> set[int]:
    """Pair private function removals/additions only when their structure is unique."""
    removed: dict[tuple[str, str], list[int]] = {}
    added: dict[tuple[str, str], list[int]] = {}

    def fingerprint(value: Any) -> tuple[str, str] | None:
        if not isinstance(value, dict) or value.get("kind") != "function":
            return None
        body = value.get("body")
        signature = value.get("signature")
        if not isinstance(body, str) or not isinstance(signature, dict):
            return None
        return body, str(signature.get("args", ""))

    for index, change in enumerate(changes):
        change_type = change.get("change_type")
        symbol = str(change.get("symbol") or "").rsplit(".", 1)[-1]
        if not symbol.startswith("_"):
            continue
        if change_type == "function_removed":
            key = fingerprint(change.get("old_value"))
            if key:
                removed.setdefault(key, []).append(index)
        elif change_type == "function_added":
            key = fingerprint(change.get("new_value"))
            if key:
                added.setdefault(key, []).append(index)

    paired: set[int] = set()
    for key in set(removed) & set(added):
        if len(removed[key]) == len(added[key]) == 1:
            paired.update(removed[key])
            paired.update(added[key])
    return paired


def _is_optional_parameter_addition(change: dict[str, Any]) -> bool:
    if change.get("change_type") != "parameter_added":
        return False
    new_value = change.get("new_value")
    return isinstance(new_value, dict) and new_value.get("default") is not None


def _rule_for_change(
    change: dict[str, Any], section: dict[str, str]
) -> dict[str, Any] | None:
    """Return one explicit rule result for a change/section pair, if applicable."""
    change_type = str(change.get("change_type") or "").casefold()
    symbol, old_name, new_name = _change_names(change)
    text_tokens = _section_tokens(section)

    if change_type in _HARMLESS_TYPES:
        return {
            "rule_id": "harmless_non_api_change",
            "action": "suppress",
            "confidence": "high",
            "reason": f"{change_type} does not change the documented API contract",
        }
    if _is_private_rename(change):
        return {
            "rule_id": "harmless_private_helper_rename",
            "action": "suppress",
            "confidence": "high",
            "reason": "private helper renames are not treated as public documentation changes",
        }
    if _is_optional_parameter_addition(change):
        return {
            "rule_id": "harmless_optional_parameter_addition",
            "action": "suppress",
            "confidence": "high",
            "reason": "the added parameter has a default and is therefore optional",
        }

    function_name, parameter_name = _function_and_parameter(symbol)
    old_tokens, new_tokens = _tokens(old_name), _tokens(new_name)
    symbol_tokens = _tokens(symbol)
    file_name_tokens = _tokens(change.get("file_path", ""))

    if change_type in {"function_renamed", "function_removed", "function_added"}:
        names = [name for name in (old_name, new_name, symbol) if name]
        matched = sorted({name for name in names if _mentions_identifier(section, name)})
        if matched:
            return {
                "rule_id": "documented_function_contract_changed",
                "action": "flag",
                "confidence": "high",
                "reason": "the section explicitly mentions the renamed, removed, or added function",
                "matched_terms": matched,
            }

    if change_type in {
        "parameter_renamed", "parameter_removed", "parameter_kind_changed",
        "parameter_default_changed",
    }:
        names = [name for name in (parameter_name, old_name, new_name) if name]
        matched = sorted({name for name in names if _mentions_identifier(section, name)})
        # A parameter name can be shared by unrelated methods. Require its
        # owning function to be documented in the same section as well.
        function_is_documented = bool(
            function_name and _mentions_identifier(section, function_name)
        )
        if matched and function_is_documented:
            return {
                "rule_id": (
                    "documented_default_changed"
                    if change_type == "parameter_default_changed"
                    else "documented_parameter_contract_changed"
                ),
                "action": "flag",
                "confidence": "high",
                "reason": "the section explicitly mentions the changed parameter",
                "matched_terms": matched,
            }

    if change_type == "parameter_added":
        new_value = change.get("new_value")
        required = isinstance(new_value, dict) and new_value.get("default") is None
        if required and function_name and _mentions_identifier(section, function_name):
            return {
                "rule_id": "required_parameter_added",
                "action": "flag",
                "confidence": "high",
                "reason": "a required argument was added to a function documented by this section",
                "matched_terms": [function_name],
            }

    if change_type in {
        "config_key_renamed", "configuration_key_rename",
        "config_value_changed", "configuration_value_change",
        "config_key_changed", "configuration_key_changed",
    }:
        key = str(change.get("key") or symbol or "")
        key_tokens = _tokens(key)
        old_key = change.get("old_key")
        new_key = change.get("new_key")
        keys = [name for name in (key, str(old_key or ""), str(new_key or "")) if name]
        matched = sorted({name for name in keys if _mentions_identifier(section, name)})
        if matched:
            return {
                "rule_id": (
                    "documented_configuration_key_changed"
                    if "rename" in change_type or "key" in change_type
                    else "documented_configuration_value_changed"
                ),
                "action": "flag",
                "confidence": "high",
                "reason": "the section explicitly documents the changed configuration key or value",
                "matched_terms": matched,
            }

    if change_type in {"behavior_removed", "retry_behavior_removed", "retry_support_removed"}:
        names = [symbol, str(change.get("old_value") or "")]
        matched = sorted({name for name in names if _mentions_identifier(section, name)})
        if matched:
            return {
                "rule_id": "documented_behavior_removed",
                "action": "flag",
                "confidence": "high",
                "reason": "the section explicitly describes behavior that was removed",
                "matched_terms": matched,
            }

    # Do not infer a rule from path tokens or generic similarity alone.
    return None


def _normalize_retrieval(
    retrieval_results: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    by_section: dict[str, dict[str, Any]] = {}
    for result in retrieval_results or []:
        for candidate in result.get("candidates", []):
            section_id = candidate.get("section_id")
            if not section_id:
                continue
            previous = by_section.get(section_id)
            if previous is None or candidate.get("score", 0.0) > previous.get("score", 0.0):
                by_section[section_id] = {
                    "score": float(candidate.get("score", 0.0)),
                    "matched_terms": list(candidate.get("matched_terms", [])),
                    "change_index": result.get("change_index"),
                }
    return by_section


def _normalize_baseline(
    baseline_candidates: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    by_section: dict[str, dict[str, Any]] = {}
    for candidate in baseline_candidates or []:
        section_id = candidate.get("section_id")
        if not section_id:
            continue
        by_section[section_id] = {
            "score": candidate.get("score", 0),
            "matched_identifiers": list(candidate.get("matched_identifiers", [])),
        }
    return by_section


def decide_sections(
    sections: list[dict[str, str]],
    changes: list[dict[str, Any]],
    baseline_candidates: list[dict[str, Any]] | None = None,
    retrieval_results: list[dict[str, Any]] | None = None,
    retrieval_threshold: float = 0.15,
) -> list[dict[str, Any]]:
    """Return a deterministic decision and complete evidence trace for each section.

    Precedence:
    1. A section-matched explicit change rule flags the section.
    2. A harmless-change rule suppresses baseline/retrieval-only evidence.
    3. Retrieval/baseline-only evidence becomes review, never an automatic flag.
    4. No evidence becomes not_stale.
    """
    if not 0.0 <= retrieval_threshold <= 1.0:
        raise ValueError("retrieval_threshold must be between 0.0 and 1.0")

    baseline = _normalize_baseline(baseline_candidates)
    retrieval = _normalize_retrieval(retrieval_results)
    decisions = []
    private_rename_pairs = _private_rename_pair_indices(changes)

    for section in sorted(sections, key=lambda item: item["section_id"]):
        section_id = section["section_id"]
        rule_evidence = []
        for change_index, change in enumerate(changes):
            evidence = _rule_for_change(change, section)
            if change_index in private_rename_pairs:
                evidence = {
                    "rule_id": "harmless_private_helper_rename",
                    "action": "suppress",
                    "confidence": "high",
                    "reason": "a uniquely matched private function removal/addition pair is treated as a private rename",
                }
            if evidence:
                rule_evidence.append({
                    "change_index": change_index,
                    "symbol": change.get("symbol"),
                    "change_type": change.get("change_type"),
                    **evidence,
                })

        positive_rules = [item for item in rule_evidence if item["action"] == "flag"]
        harmless_rules = [item for item in rule_evidence if item["action"] == "suppress"]
        baseline_evidence = baseline.get(section_id)
        retrieval_evidence = retrieval.get(section_id)
        retrieval_is_candidate = (
            retrieval_evidence is not None
            and retrieval_evidence["score"] >= retrieval_threshold
        )

        if positive_rules:
            classification, confidence, flag = "stale", "high", True
            rationale = "An explicit rule matched documented content."
        elif harmless_rules:
            classification, confidence, flag = "not_stale", "high", False
            rationale = "A harmless-change rule suppresses weaker lexical evidence."
        elif retrieval_is_candidate or baseline_evidence:
            classification, confidence, flag = "review", "low", False
            rationale = "Lexical retrieval suggests relevance but does not prove staleness."
        else:
            classification, confidence, flag = "not_stale", "none", False
            rationale = "No explicit rule or retrieval evidence matched this section."

        decisions.append({
            "section_id": section_id,
            "classification": classification,
            "flag": flag,
            "confidence": confidence,
            "evidence_level": (
                "rule" if positive_rules else
                "suppressed" if harmless_rules else
                "retrieval" if retrieval_is_candidate or baseline_evidence else
                "none"
            ),
            "rationale": rationale,
            "rule_evidence": rule_evidence,
            "baseline_evidence": baseline_evidence,
            "retrieval_evidence": retrieval_evidence,
        })

    return decisions


def run_hybrid(
    sections: list[dict[str, str]],
    changes: list[dict[str, Any]],
    baseline_candidates: list[dict[str, Any]] | None = None,
    retrieval_results: list[dict[str, Any]] | None = None,
    retrieval_threshold: float = 0.15,
) -> dict[str, Any]:
    """Run retrieval when evidence was not supplied, then make hybrid decisions."""
    if retrieval_results is None:
        from stalemate.retrieval import retrieve_changes
        retriever_results = retrieve_changes(sections, changes)
    else:
        retriever_results = retrieval_results

    decisions = decide_sections(
        sections=sections,
        changes=changes,
        baseline_candidates=baseline_candidates,
        retrieval_results=retriever_results,
        retrieval_threshold=retrieval_threshold,
    )
    return {
        "retrieval_threshold": retrieval_threshold,
        "precedence": [
            "section-matched explicit rules flag stale documentation",
            "harmless-change rules suppress weaker baseline/retrieval-only evidence",
            "retrieval or baseline candidates without a rule are review-only",
            "sections without evidence are not_stale",
        ],
        "decisions": decisions,
        "flagged_section_ids": [
            item["section_id"] for item in decisions if item["flag"]
        ],
        "review_section_ids": [
            item["section_id"] for item in decisions
            if item["classification"] == "review"
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run StaleMate's rule-based hybrid decision engine.")
    parser.add_argument("--docs", type=Path, default=Path("testbed/base/docs"))
    parser.add_argument("--changes", type=Path, required=True,
                        help="JSON file containing a list of structured source-change records")
    parser.add_argument("--output", type=Path, default=Path("results/hybrid/decisions.json"))
    parser.add_argument("--threshold", type=float, default=0.15)
    args = parser.parse_args()

    sections = index_markdown_sections(args.docs)
    changes = json.loads(args.changes.read_text(encoding="utf-8"))
    if not isinstance(changes, list):
        raise ValueError("--changes must contain a JSON list of change records")
    result = run_hybrid(sections, changes, retrieval_threshold=args.threshold)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        f"Hybrid complete: {len(result['flagged_section_ids'])} stale, "
        f"{len(result['review_section_ids'])} review-only"
    )
    print(f"Artifacts written to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
