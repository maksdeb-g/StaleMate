"""Validate the FetchKit stale-documentation dataset using only the standard library."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "base"
CASES = ROOT / "cases"
SPLIT_FILE = ROOT / "split.json"

EXPECTED = {
    "01_rename_timeout": ("parameter_rename", ["src/fetchkit/client.py"], ["docs/usage.md#Timeouts"]),
    "02_rename_parse": ("function_rename", ["src/fetchkit/parsing.py"], ["docs/README.md#Quick start", "docs/usage.md#Parsing responses", "docs/faq.md#Why does parsing fail?"]),
    "03_remove_retries": ("parameter_and_behavior_removal", ["src/fetchkit/client.py"], ["docs/usage.md#Retries"]),
    "04_remove_cache_get": ("function_removal", ["src/fetchkit/cache.py"], ["docs/usage.md#Caching responses"]),
    "05_default_get_timeout": ("default_value_change", ["src/fetchkit/client.py"], ["docs/usage.md#Timeouts"]),
    "06_default_retries": ("default_value_change", ["src/fetchkit/client.py"], ["docs/usage.md#Retries"]),
    "07_post_required_headers": ("required_parameter_added", ["src/fetchkit/client.py"], ["docs/usage.md#Sending data with POST"]),
    "08_config_rename_ttl": ("configuration_key_rename", ["config.json"], ["docs/config.md#cache_ttl"]),
    "09_config_timeout": ("configuration_value_change", ["config.json"], ["docs/config.md#timeout"]),
    "10_prose_post_timeout": ("default_value_change", ["src/fetchkit/client.py"], ["docs/usage.md#Timeouts", "docs/faq.md#How long until an upload gives up?"]),
    "11_config_base_url": ("configuration_value_change", ["config.json"], ["docs/config.md#base_url", "docs/faq.md#Where do requests go?"]),
    "12_harmless_local_var": ("local_variable_rename", ["src/fetchkit/client.py"], []),
    "13_harmless_docstring": ("docstring_only_change", ["src/fetchkit/client.py"], []),
    "14_harmless_verify_param": ("undocumented_optional_parameter", ["src/fetchkit/client.py"], []),
    "15_harmless_private_rename": ("private_helper_rename", ["src/fetchkit/client.py"], []),
}
EXPECTED_DEVELOPMENT = ["01_rename_timeout", "03_remove_retries", "05_default_get_timeout", "08_config_rename_ttl", "10_prose_post_timeout", "12_harmless_local_var", "14_harmless_verify_param", "15_harmless_private_rename"]
EXPECTED_HELD_OUT = ["02_rename_parse", "04_remove_cache_get", "06_default_retries", "07_post_required_headers", "09_config_timeout", "11_config_base_url", "13_harmless_docstring"]


def documentation_sections() -> set[str]:
    sections: set[str] = set()
    for doc in sorted((BASE / "docs").glob("*.md")):
        for heading in re.findall(r"^##\s+(.+?)\s*$", doc.read_text(encoding="utf-8"), flags=re.MULTILINE):
            sections.add(f"docs/{doc.name}#{heading}")
    return sections


def main() -> int:
    errors: list[str] = []
    expected_ids = set(EXPECTED)
    actual_ids = {p.name for p in CASES.iterdir() if p.is_dir()} if CASES.exists() else set()
    if actual_ids != expected_ids:
        errors.append(f"case inventory mismatch: expected {len(expected_ids)}, found {len(actual_ids)}")
        if expected_ids - actual_ids:
            errors.append("missing cases: " + ", ".join(sorted(expected_ids - actual_ids)))
        if actual_ids - expected_ids:
            errors.append("unexpected cases: " + ", ".join(sorted(actual_ids - expected_ids)))

    valid_sections = documentation_sections()
    for case_id, (expected_type, expected_files, expected_stale) in EXPECTED.items():
        case_dir = CASES / case_id
        labels_path = case_dir / "labels.json"
        after_dir = case_dir / "after"
        if not labels_path.is_file():
            errors.append(f"{case_id}: missing labels.json")
            continue
        if not after_dir.is_dir():
            errors.append(f"{case_id}: missing after/ directory")
            continue
        try:
            labels = json.loads(labels_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{case_id}: invalid labels.json ({exc})")
            continue

        if labels.get("case_id") != case_id:
            errors.append(f"{case_id}: case_id does not match directory")
        if labels.get("change_type") != expected_type:
            errors.append(f"{case_id}: incorrect change_type")
        if labels.get("changed_files") != expected_files:
            errors.append(f"{case_id}: changed_files do not match ground truth")
        if labels.get("stale_sections") != expected_stale:
            errors.append(f"{case_id}: stale_sections do not match ground truth")
        for section_id in labels.get("stale_sections", []):
            if section_id not in valid_sections:
                errors.append(f"{case_id}: unknown documentation section {section_id}")

        changed_files = labels.get("changed_files", [])
        if not isinstance(changed_files, list) or not changed_files:
            errors.append(f"{case_id}: changed_files must be a non-empty list")
            continue
        safe_paths: set[str] = set()
        for relative_path in changed_files:
            if not isinstance(relative_path, str) or Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
                errors.append(f"{case_id}: unsafe changed-file path {relative_path!r}")
                continue
            safe_paths.add(relative_path)
            base_file = BASE / relative_path
            after_file = after_dir / relative_path
            if not base_file.is_file():
                errors.append(f"{case_id}: changed file does not exist in base: {relative_path}")
            if not after_file.is_file():
                errors.append(f"{case_id}: changed file missing from after/: {relative_path}")
            elif base_file.is_file() and after_file.read_bytes() == base_file.read_bytes():
                errors.append(f"{case_id}: after file is identical to base: {relative_path}")

        actual_after_files = {p.relative_to(after_dir).as_posix() for p in after_dir.rglob("*") if p.is_file()}
        if actual_after_files != safe_paths:
            errors.append(f"{case_id}: after/ files {sorted(actual_after_files)} do not match changed_files {sorted(safe_paths)}")
        if case_id in {"12_harmless_local_var", "13_harmless_docstring", "14_harmless_verify_param", "15_harmless_private_rename"} and labels.get("stale_sections") != []:
            errors.append(f"{case_id}: harmless case must have no stale sections")

    try:
        split = json.loads(SPLIT_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"invalid or missing split.json ({exc})")
        split = {}
    development = split.get("development", [])
    held_out = split.get("held_out", [])
    if development != EXPECTED_DEVELOPMENT:
        errors.append("development split does not match the documented deterministic split")
    if held_out != EXPECTED_HELD_OUT:
        errors.append("held_out split does not match the documented deterministic split")
    if set(development) & set(held_out):
        errors.append("development and held_out splits overlap")
    if set(development) | set(held_out) != expected_ids or len(development) + len(held_out) != len(expected_ids):
        errors.append("development and held_out must cover each of the 15 cases exactly once")

    if errors:
        print("Dataset validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Dataset validation passed: 15 cases (8 development, 7 held-out; 4 harmless).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
