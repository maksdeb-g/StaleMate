"""End-to-end command-line interface for StaleMate."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from stalemate.baseline import identifiers_from_changes, index_markdown_sections, search_sections
from stalemate.change_extractor import compare_snapshots
from stalemate.hybrid import run_hybrid
from stalemate.report import build_evidence_report, render_text_report, write_report_files
from stalemate.retrieval import retrieve_changes


class InputError(ValueError):
    """Raised when a user-supplied input cannot be analyzed safely."""


def _supported_files(root: Path) -> list[Path]:
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and path.suffix.casefold() in {".py", ".json"}
    )


def _validate_directory(path: Path, label: str, suffixes: set[str]) -> list[Path]:
    if not path.exists():
        raise InputError(f"{label} directory does not exist: {path}")
    if not path.is_dir():
        raise InputError(f"{label} path is not a directory: {path}")
    files = sorted(
        item for item in path.rglob("*")
        if item.is_file() and item.suffix.casefold() in suffixes
    )
    if not files:
        expected = ", ".join(sorted(suffixes))
        raise InputError(
            f"No supported files found in {label} directory {path}. "
            f"Expected at least one of: {expected}"
        )
    return files


def _json_change(
    file_path: str,
    symbol: str,
    change_type: str,
    old_value: Any,
    new_value: Any,
    *,
    key: str | None = None,
    old_key: str | None = None,
    new_key: str | None = None,
) -> dict[str, Any]:
    change: dict[str, Any] = {
        "file_path": file_path,
        "symbol": symbol,
        "change_type": change_type,
        "old_value": old_value,
        "new_value": new_value,
        "line_before": None,
        "line_after": None,
    }
    if key is not None:
        change["key"] = key
    if old_key is not None:
        change["old_key"] = old_key
    if new_key is not None:
        change["new_key"] = new_key
    return change


def _compare_json_values(
    before: Any, after: Any, file_path: str, prefix: str = ""
) -> list[dict[str, Any]]:
    """Return deterministic records for changed JSON configuration keys and values."""
    changes: list[dict[str, Any]] = []
    if isinstance(before, dict) and isinstance(after, dict):
        old_keys, new_keys = set(before), set(after)
        removed, added = sorted(old_keys - new_keys), sorted(new_keys - old_keys)

        # Infer a rename only when exactly one key disappeared and one appeared
        # within the same object. Otherwise retain explicit add/remove evidence.
        if len(removed) == len(added) == 1:
            old_key, new_key = removed[0], added[0]
            old_path = f"{prefix}.{old_key}" if prefix else old_key
            new_path = f"{prefix}.{new_key}" if prefix else new_key
            changes.append(_json_change(
                file_path, f"{old_path} -> {new_path}", "configuration_key_rename",
                before[old_key], after[new_key],
                key=new_key, old_key=old_key, new_key=new_key,
            ))
            removed, added = [], []

        for key in removed:
            path = f"{prefix}.{key}" if prefix else key
            changes.append(_json_change(
                file_path, path, "configuration_key_changed",
                before[key], None, key=key, old_key=key,
            ))
        for key in added:
            path = f"{prefix}.{key}" if prefix else key
            changes.append(_json_change(
                file_path, path, "configuration_key_changed",
                None, after[key], key=key, new_key=key,
            ))
        for key in sorted(old_keys & new_keys):
            path = f"{prefix}.{key}" if prefix else key
            changes.extend(_compare_json_values(
                before[key], after[key], file_path, path
            ))
        return changes

    if before != after:
        leaf = prefix.rsplit(".", 1)[-1] if prefix else Path(file_path).stem
        changes.append(_json_change(
            file_path, prefix or leaf, "configuration_value_change",
            before, after, key=leaf,
        ))
    return changes


def compare_json_snapshots(before_root: Path, after_root: Path) -> list[dict[str, Any]]:
    """Compare JSON files shared by two complete source snapshots."""
    before_files = {
        path.relative_to(before_root).as_posix(): path
        for path in before_root.rglob("*.json")
    }
    after_files = {
        path.relative_to(after_root).as_posix(): path
        for path in after_root.rglob("*.json")
    }
    changes: list[dict[str, Any]] = []
    for relative in sorted(set(before_files) | set(after_files)):
        if relative not in before_files:
            changes.append(_json_change(
                relative, "@file", "configuration_key_changed",
                None, relative, key=Path(relative).stem,
            ))
            continue
        if relative not in after_files:
            changes.append(_json_change(
                relative, "@file", "configuration_key_changed",
                relative, None, key=Path(relative).stem,
            ))
            continue
        try:
            old = json.loads(before_files[relative].read_text(encoding="utf-8"))
            new = json.loads(after_files[relative].read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InputError(f"Cannot read JSON configuration {relative}: {exc}") from exc
        changes.extend(_compare_json_values(old, new, relative))

    return sorted(
        changes,
        key=lambda item: (
            item["file_path"], item["symbol"], item["change_type"],
            json.dumps(item.get("old_value"), sort_keys=True, ensure_ascii=False),
            json.dumps(item.get("new_value"), sort_keys=True, ensure_ascii=False),
        ),
    )


def _overlay_snapshot(before: Path, partial_after: Path, destination: Path) -> None:
    """Copy the before snapshot and overlay files supplied by a partial after directory."""
    shutil.copytree(before, destination)
    for source in sorted(path for path in partial_after.rglob("*") if path.is_file()):
        relative = source.relative_to(partial_after)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def analyze(
    before: Path,
    after: Path,
    docs: Path,
    *,
    threshold: float = 0.15,
    after_overlay: bool = False,
) -> dict[str, Any]:
    """Run extraction, indexing, baseline, retrieval, hybrid decisions, and reporting."""
    before_files = _validate_directory(before, "before", {".py", ".json"})
    after_files = _validate_directory(after, "after", {".py", ".json"})
    markdown_files = _validate_directory(docs, "documentation", {".md"})

    sections = index_markdown_sections(docs)
    if not sections:
        raise InputError(
            f"No level-two Markdown sections (## headings) found in documentation directory: {docs}"
        )

    def run_against(after_root: Path) -> dict[str, Any]:
        extraction = compare_snapshots(before, after_root)
        if extraction["errors"]:
            details = "; ".join(
                f"{item['file_path']}: {item['error_type']}: {item['message']}"
                for item in extraction["errors"]
            )
            raise InputError(f"Could not parse source snapshot(s): {details}")
        changes = list(extraction["changes"])
        changes.extend(compare_json_snapshots(before, after_root))
        changes.sort(key=lambda item: (
            item.get("file_path", ""), item.get("symbol", ""),
            item.get("change_type", ""),
        ))

        baseline_candidates = search_sections(
            sections, identifiers_from_changes(changes)
        )
        retrieval_results = retrieve_changes(sections, changes)
        hybrid = run_hybrid(
            sections,
            changes,
            baseline_candidates=baseline_candidates,
            retrieval_results=retrieval_results,
            retrieval_threshold=threshold,
        )
        report = build_evidence_report(sections, changes, hybrid["decisions"])
        report["analysis"] = {
            "source_file_count_before": len(before_files),
            "source_file_count_after": len(after_files),
            "documentation_file_count": len(markdown_files),
            "change_count": len(changes),
            "retrieval_threshold": threshold,
        }
        return report

    if after_overlay:
        with tempfile.TemporaryDirectory(prefix="stalemate-overlay-") as temporary:
            merged = Path(temporary) / "after"
            _overlay_snapshot(before, after, merged)
            return run_against(merged)
    return run_against(after)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stalemate",
        description="Find documentation sections that may be stale after source changes.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser(
        "check", help="analyze source snapshots and their documentation"
    )
    check.add_argument("--before", type=Path, required=True, help="before source snapshot directory")
    check.add_argument("--after", type=Path, required=True, help="after source snapshot directory")
    check.add_argument("--docs", type=Path, required=True, help="Markdown documentation directory")
    check.add_argument(
        "--format", "--output-format", dest="format", choices=("text", "json"), default="text",
        help="stdout format (default: readable text report)",
    )
    check.add_argument(
        "--output-dir", type=Path, default=Path("results"),
        help="directory for evidence_report.json and evidence_report.txt",
    )
    check.add_argument(
        "--threshold", type=float, default=0.15,
        help="minimum TF-IDF score for review candidates (0.0 to 1.0; default: 0.15)",
    )
    check.add_argument(
        "--after-overlay", action="store_true",
        help="treat --after as a partial overlay on --before (useful for testbed cases)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if not 0.0 <= args.threshold <= 1.0:
            raise InputError("--threshold must be between 0.0 and 1.0")
        report = analyze(
            args.before,
            args.after,
            args.docs,
            threshold=args.threshold,
            after_overlay=args.after_overlay,
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        json_path = args.output_dir / "evidence_report.json"
        text_path = args.output_dir / "evidence_report.txt"
        # Rebuild the text from the exact same report object written to JSON.
        from stalemate.report import write_report_files
        write_report_files(report, json_path, text_path)

        if args.format == "json":
            print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
        else:
            print(render_text_report(report), end="")
            print(f"JSON report: {json_path}")
            print(f"Text report: {text_path}")
        return 0
    except (InputError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # keep unexpected failures distinct from bad input
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
