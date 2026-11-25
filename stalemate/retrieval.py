"""Deterministic TF-IDF retrieval for documentation sections."""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_SEMANTIC_FIELDS = {"kind", "returns", "default", "annotation", "value", "bases", "decorators"}
_CONTAINER_FIELDS = {"args", "keywords"}
_IGNORED_FIELDS = {"body", "signature", "line", "line_before", "line_after"}


def tokenize_text(value: str) -> list[str]:
    """Split identifiers and prose into case-folded terms deterministically."""
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return [token.casefold() for token in _TOKEN_RE.findall(value)]


def _append_relevant_value(value: Any, terms: list[str], parent_key: str | None = None) -> None:
    """Collect useful change context while excluding AST body/signature dumps."""
    if isinstance(value, dict):
        for key in sorted(value):
            if key in _IGNORED_FIELDS:
                continue
            child = value[key]
            if key in _SEMANTIC_FIELDS or parent_key in {"args", "keywords"}:
                terms.extend(tokenize_text(str(key)))
            if key in _SEMANTIC_FIELDS or key in _CONTAINER_FIELDS or parent_key in {"args", "keywords"}:
                _append_relevant_value(child, terms, key)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _append_relevant_value(child, terms, parent_key)
    elif value is not None and isinstance(value, (str, int, float, bool)):
        terms.extend(tokenize_text(str(value)))


def change_to_query(change: dict[str, Any]) -> str:
    """Create a stable lexical query from one structured source-change record."""
    terms: list[str] = []
    for field in ("symbol", "change_type", "file_path"):
        terms.extend(tokenize_text(str(change.get(field, ""))))
    _append_relevant_value(change.get("old_value"), terms)
    _append_relevant_value(change.get("new_value"), terms)
    metadata = change.get("metadata")
    if isinstance(metadata, dict):
        _append_relevant_value(metadata, terms)
    return " ".join(terms)


def _term_weights(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    counts = Counter(tokens)
    return {
        term: (1.0 + math.log(count)) * idf[term]
        for term, count in sorted(counts.items())
        if term in idf
    }


def _norm(vector: dict[str, float]) -> float:
    return math.sqrt(sum(weight * weight for weight in vector.values()))


class TfidfRetriever:
    """Small standard-library TF-IDF index with cosine-similarity ranking.

    TF is 1 + ln(term frequency); smoothed IDF is ln((1 + N)/(1 + df)) + 1.
    Results with zero lexical overlap are omitted. Ties are broken by section ID.
    """

    def __init__(self, sections: list[dict[str, str]]) -> None:
        ordered = sorted(sections, key=lambda item: item["section_id"])
        self.section_ids = [section["section_id"] for section in ordered]
        self.section_text = {
            section["section_id"]: section.get("text", "") for section in ordered
        }
        tokenized = {
            section_id: tokenize_text(self.section_text[section_id])
            for section_id in self.section_ids
        }
        document_frequency: Counter[str] = Counter()
        for tokens in tokenized.values():
            document_frequency.update(set(tokens))
        document_count = len(self.section_ids)
        self.idf = {
            term: math.log((1 + document_count) / (1 + frequency)) + 1.0
            for term, frequency in sorted(document_frequency.items())
        }
        self.vectors = {
            section_id: _term_weights(tokenized[section_id], self.idf)
            for section_id in self.section_ids
        }
        self.norms = {
            section_id: _norm(self.vectors[section_id])
            for section_id in self.section_ids
        }

    def retrieve(
        self,
        query: str,
        threshold: float = 0.0,
        top_k: int | None = None,
    ) -> list[dict[str, Any]]:
        """Rank sections by cosine similarity and include term-level evidence."""
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be between 0.0 and 1.0")
        if top_k is not None and top_k < 1:
            raise ValueError("top_k must be at least 1 when provided")

        query_tokens = tokenize_text(query)
        query_vector = _term_weights(query_tokens, self.idf)
        query_norm = _norm(query_vector)
        if not query_vector or query_norm == 0.0:
            return []

        results: list[dict[str, Any]] = []
        for section_id in self.section_ids:
            document_vector = self.vectors[section_id]
            document_norm = self.norms[section_id]
            if document_norm == 0.0:
                continue
            shared_terms = sorted(set(query_vector) & set(document_vector))
            if not shared_terms:
                continue
            denominator = query_norm * document_norm
            contributions = [
                {
                    "term": term,
                    "contribution": query_vector[term] * document_vector[term] / denominator,
                }
                for term in shared_terms
            ]
            contributions.sort(key=lambda item: (-item["contribution"], item["term"]))
            score = sum(item["contribution"] for item in contributions)
            if score + 1e-15 < threshold:
                continue
            results.append({
                "section_id": section_id,
                "score": score,
                "matched_terms": [item["term"] for item in contributions],
                "term_contributions": contributions,
            })

        results.sort(key=lambda item: (-item["score"], item["section_id"]))
        return results[:top_k] if top_k is not None else results


def retrieve_changes(
    sections: list[dict[str, str]],
    changes: list[dict[str, Any]],
    threshold: float = 0.0,
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """Retrieve candidate documentation sections independently for each change."""
    retriever = TfidfRetriever(sections)
    results = []
    for index, change in enumerate(changes):
        query = change_to_query(change)
        results.append({
            "change_index": index,
            "file_path": change.get("file_path"),
            "symbol": change.get("symbol"),
            "change_type": change.get("change_type"),
            "query": query,
            "candidates": retriever.retrieve(query, threshold=threshold, top_k=top_k),
        })
    return results
