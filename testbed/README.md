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
