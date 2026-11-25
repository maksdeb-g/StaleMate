# FetchKit Testbed

This directory contains the controlled source snapshot and documentation corpus used to evaluate StaleMate.

## Layout

- `base/` — unchanged reference snapshot, including the four Markdown documents.
- `cases/<case-id>/after/` — only the file(s) changed by that case, using their original paths relative to the base snapshot.
- `cases/<case-id>/labels.json` — ground-truth change type, changed-file paths, and stale documentation section IDs.
- `split.json` — deterministic development and held-out case assignments.
- `check_labels.py` — standard-library validator for the complete dataset.

A case is reconstructed by overlaying its `after/` files on `base/`. Files not present under a case's `after/` directory are unchanged from the base snapshot.

## Case coverage

The 15 cases cover renamed parameters and functions, removed behavior, changed defaults, added parameters, configuration-contract changes, and four harmless changes. Cases 12–15 are negative examples and intentionally have empty `stale_sections`.

Cases 08 and 09 change configuration keys or values that the sample runtime does not read for those behaviors. They represent changes to the documented configuration contract, not runtime behavior changes. Case 11 changes `base_url`, which is read by the URL-normalization helper and therefore changes the host used for relative requests.

Case 04 removes the `cache_get` helper while retaining the module file. Case 13 changes only a docstring. Case 14 adds an optional `verify` parameter that is intentionally unused and undocumented. Case 15 renames a private helper and updates its internal call sites.

## Validation

From this directory, run:

```powershell
python check_labels.py
```

The validator checks the exact 15-case inventory, case snapshots and changed-file paths, expected labels, documentation section references, deterministic split coverage, and the four harmless negative labels.

## Identifier-search baseline

From the repository root, run:

```powershell
python -m stalemate.baseline --testbed testbed --output results/baseline
```

The baseline compares extracted source-change identifiers (plus changed JSON configuration keys and scalar values) against exact, case-insensitive identifier tokens in each level-two Markdown section. Snake case, camel case, punctuation, and letter case are normalized into tokens. A section is a candidate when at least one token matches; its score is the number of distinct matched tokens. The baseline does not use semantic similarity, labels, or hybrid rules.

The command writes:

- `results/baseline/predictions.json` — per-case changed identifiers, candidate section IDs, match evidence, and scores.
- `results/baseline/metrics.json` — aggregate and per-case section-level confusion counts and rates.

The evaluation universe is every level-two section indexed from the four Markdown documents in `base/docs`. For each case, every section is classified once as positive (stale) or negative (not stale). Thus TN counts sections absent from both the prediction and ground truth, and all cases use the same fixed section universe. Generated result files are reproducible artifacts and are not committed by default.
