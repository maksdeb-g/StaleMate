# FetchKit Testbed

This directory contains the controlled source snapshot and documentation corpus used to evaluate StaleMate.


## End-to-end CLI (recommended)

Install StaleMate from the repository root with `python -m pip install -e .`, then run the complete pipeline against a stale case:

```powershell
stalemate check --before testbed\base --after testbed\cases\01_rename_timeout\after --after-overlay --docs testbed\base\docs
```

Run a harmless case to confirm that it does not produce a stale flag:

```powershell
stalemate check --before testbed\base --after testbed\cases\12_harmless_local_var\after --after-overlay --docs testbed\base\docs
```

The case `after/` directories contain only changed files. The `--after-overlay` option reconstructs a complete after snapshot by copying the before directory and overlaying those changed files. For complete after snapshots, omit this option. Use `--format json` to print JSON to stdout; both JSON and text reports are saved under `results/` by default.

The component-level commands below remain available for testing individual pipeline stages.

## Layout

- \`base/\` — unchanged reference snapshot, including the four Markdown documents.
- \`cases/<case-id>/after/\` — only the file(s) changed by that case, using their original paths relative to the base snapshot.
- \`cases/<case-id>/labels.json\` — ground-truth change type, changed-file paths, and stale documentation section IDs.
- \`split.json\` — deterministic development and held-out case assignments.
- \`check_labels.py\` — standard-library validator for the complete dataset.

A case is reconstructed by overlaying its \`after/\` files on \`base/\`. Files not present under a case's \`after/\` directory are unchanged from the base snapshot.

## Case coverage

The 15 cases cover renamed parameters and functions, removed behavior, changed defaults, added parameters, configuration-contract changes, and four harmless changes. Cases 12–15 are negative examples and intentionally have empty \`stale_sections\`.

Cases 08 and 09 change configuration keys or values that the sample runtime does not read for those behaviors. They represent changes to the documented configuration contract, not runtime behavior changes. Case 11 changes \`base_url\`, which is read by the URL-normalization helper and therefore changes the host used for relative requests.

Case 04 removes the \`cache_get\` helper while retaining the module file. Case 13 changes only a docstring. Case 14 adds an optional \`verify\` parameter that is intentionally unused and undocumented. Case 15 renames a private helper and updates its internal call sites.

## Validation

From this directory, run:

\`\`\`powershell
python check_labels.py
\`\`\`

The validator checks the exact 15-case inventory, case snapshots and changed-file paths, expected labels, documentation section references, deterministic split coverage, and the four harmless negative labels.

## Identifier-search baseline

From the repository root, run:

\`\`\`powershell
python -m stalemate.baseline --testbed testbed --output results/baseline
\`\`\`

The baseline compares extracted source-change identifiers (plus changed JSON configuration keys and scalar values) against exact, case-insensitive identifier tokens in each level-two Markdown section. Snake case, camel case, punctuation, and letter case are normalized into tokens. A section is a candidate when at least one token matches; its score is the number of distinct matched tokens. The baseline does not use semantic similarity, labels, or hybrid rules.

The command writes:

- \`results/baseline/predictions.json\` — per-case changed identifiers, candidate section IDs, match evidence, and scores.
- \`results/baseline/metrics.json\` — aggregate and per-case section-level confusion counts and rates.

The evaluation universe is every level-two section indexed from the four Markdown documents in \`base/docs\`. For each case, every section is classified once as positive (stale) or negative (not stale). Thus TN counts sections absent from both the prediction and ground truth, and all cases use the same fixed section universe. Generated result files are reproducible artifacts and are not committed by default.

## TF-IDF retrieval

The retrieval component indexes the same level-two Markdown sections but ranks them using lexical similarity rather than exact identifier overlap. Each source-change record is converted into its own query using the changed symbol, change type, file path, and relevant old/new signature or configuration values. AST body and signature dumps are excluded from query construction.

The implementation uses only the Python standard library:

- Tokenization splits snake_case and camelCase and normalizes case and punctuation.
- Term frequency is weighted as \`1 + ln(count)\`.
- Smoothed inverse document frequency is \`ln((1 + N) / (1 + df)) + 1\`, where \`N\` is the number of indexed sections and \`df\` is the number of sections containing the term.
- Candidate scores are cosine similarity between the query and section TF-IDF vectors.
- Results include the score, matched terms, and each matched term's contribution to the cosine score. Zero-overlap sections are omitted, and ties are broken by section ID.

Example use from the repository root:

\`\`\`python
from stalemate.baseline import index_markdown_sections
from stalemate.retrieval import TfidfRetriever, change_to_query

sections = index_markdown_sections("testbed/base/docs")
retriever = TfidfRetriever(sections)
query = change_to_query({
    "file_path": "src/fetchkit/client.py",
    "symbol": "get.timeout",
    "change_type": "parameter_default_changed",
    "old_value": {"default": "30"},
    "new_value": {"default": "60"},
})
candidates = retriever.retrieve(query, threshold=0.0, top_k=5)
\`\`\`

The default threshold is \`0.0\`, which retains every section with non-zero lexical similarity; \`top_k\` is unlimited unless supplied. These are transparent retrieval defaults, not values optimized against the labels. If a stricter threshold or candidate limit is selected later, select it using development cases only and keep the held-out cases untouched. Retrieval candidates are evidence for later rule-based/hybrid decisions; this module does not decide whether documentation is stale.

## Rule-based and hybrid decisions

The hybrid component combines structured source-change records, the Markdown section index, optional exact-identifier baseline candidates, and TF-IDF retrieval evidence. It applies deterministic rules only when a change is matched to content actually present in a documentation section.

Explicit rules cover documented function renames/removals, parameter renames/removals/kind/default changes (requiring both the owning function and parameter to appear in the same section), newly required parameters, documented behavior removal, and configuration key/value changes. Harmless local-variable, docstring/comment-only, optional-parameter, and private-helper rename changes are treated as suppressors.

Decision precedence is fixed:

1. A section-matched explicit rule produces \`stale\` with high confidence.
2. A harmless-change rule suppresses weaker baseline or retrieval evidence and produces \`not_stale\`.
3. Baseline or retrieval candidates without an explicit rule produce \`review\`, never an automatic stale flag.
4. A section without matching evidence produces \`not_stale\`.

Similarity is therefore a discovery signal, not proof of stale documentation. The default review threshold is \`0.15\`; it is a conservative initial setting, not a value optimized against held-out labels. Any calibration must use development cases only, and the chosen configuration must be frozen before held-out evaluation.

Run with a JSON list of structured source-change records:

\`\`\`powershell
python -m stalemate.hybrid --changes results/changes.json --output results/hybrid/decisions.json
\`\`\`

The output contains a decision for every indexed section, rule evidence, baseline/retrieval evidence, a rationale, and the final stale/review section ID lists. Configuration-change records can be supplied using \`configuration_key_rename\` or \`configuration_value_change\` change types with a \`key\` or \`symbol\` field.


## Evidence traces and human-readable reports

The evidence report expands each hybrid section decision into an auditable record. It includes the section ID and heading, stale/review/not-stale classification, explanation, confidence and evidence-level meanings, related source changes, before/after values, source line locations, applied rules, baseline matches, TF-IDF evidence, and excerpts from the matched documentation text.

Confidence labels are descriptive rather than calibrated probabilities:

- high means a deterministic rule matched or suppressed a change; it is not a probability estimate.
- low means lexical evidence makes the section a review candidate, not a confirmed stale section.
- none means no supporting evidence was found.

Generate the hybrid decisions first, then build the report from the same structured change records:

\`\`\`powershell
python -m stalemate.hybrid --changes results/changes.json --output results/hybrid/decisions.json
python -m stalemate.report --changes results/changes.json --decisions results/hybrid/decisions.json --docs testbed/base/docs
\`\`\`

The report command writes:

- \`results/hybrid/evidence_report.json\` — complete, stable, machine-readable evidence for every indexed section.
- \`results/hybrid/evidence_report.txt\` — readable report containing summary counts and details for stale and review-candidate sections.

The JSON output is sorted by section ID and serialized with sorted keys. Retrieval-only evidence remains review-only; the report does not rewrite documentation or claim that lexical similarity proves staleness.


## Held-out evaluation

Run the reproducible baseline-versus-hybrid evaluation from the repository root:

\`\`\`powershell
python -m stalemate.evaluate --testbed testbed --output results/evaluation
\`\`\`

The runner validates the fixed split and scores only the seven held-out cases. The eight development cases are not included in the reported metrics. The hybrid retrieval review threshold defaults to \`0.15\`; pass \`--threshold\` only when using a value selected without consulting held-out labels. Do not tune rules or thresholds against the held-out results.

The primary evaluation unit is one documentation section in one case. Every held-out case uses the same universe of level-two Markdown sections from \`testbed/base/docs\`. The baseline predicts positive when exact identifier search returns a section. The hybrid predicts positive only when its final classification is \`stale\`. A \`review\` classification is not counted as confirmed stale documentation; a separate review-inclusive metric counts both \`stale\` and \`review\` as candidates.

The report includes section-level and case-level confusion counts, precision, recall, false-positive rate, accuracy, per-case results, and exact-match status. The section-level counts are checked against the expected number of held-out cases multiplied by the section-universe size.

Generated files under \`results/evaluation/\`:

- \`predictions.json\` — per-case ground truth, extracted source/configuration changes, baseline candidates, hybrid decisions, and evidence reports.
- \`metrics.json\` — evaluation protocol, fixed section universe, threshold, aggregate metrics, confusion matrices, and per-case metrics.
- \`metrics.csv\` — aggregate and per-case section-level metrics in tabular form.
- \`error_analysis.json\` — false-positive and false-negative sections with associated hybrid evidence where available.
- \`results.md\` — concise methodology, result tables, error list, and limitations.

The testbed contains only 15 controlled cases, of which seven are held out. These results are useful for comparing the two approaches on this dataset, but do not establish generalization to arbitrary repositories, programming languages, or documentation styles. In particular, indirect or prose-level references may not be captured by section-level labels or explicit identifier-based rules. Generated evaluation artifacts are not committed by default.
