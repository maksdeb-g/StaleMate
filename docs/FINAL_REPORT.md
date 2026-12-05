# StaleMate: Final Project Report

> **Status:** Draft project report based on the implemented repository and the recorded held-out evaluation. Confirm formatting and any required sections against the course submission guidelines before submission.

## 1. Introduction

Software documentation can become outdated when source code changes but the corresponding documentation is not updated. Changes to function names, parameters, default values, configuration keys, or behavior can leave instructions and examples inconsistent with the implementation. Finding these inconsistencies manually becomes more difficult as a project grows.

StaleMate was developed as a deterministic hybrid rule-and-retrieval tool for identifying documentation sections that may be stale after source-code changes. Its objective is to compare source snapshots, locate potentially affected Markdown sections, and provide evidence that helps a developer decide what needs review.

StaleMate is an advisory system. It identifies potential documentation issues but does not automatically rewrite or repair documentation.

## 2. Scope and objectives

The implemented system focuses on:
- Comparing before-and-after Python source snapshots.
- Detecting changes in JSON configuration files.
- Indexing Markdown documentation by level-two headings.
- Finding related documentation sections through exact identifier matching and TF-IDF retrieval.
- Applying deterministic rules to classify supported stale-documentation patterns.
- Producing explanations and evidence reports.
- Comparing the hybrid method with an identifier-search baseline on a controlled held-out dataset.

The current implementation does not claim full semantic understanding, multi-language support, or automatic documentation repair.

## 3. Dataset construction and labeling

The project uses a controlled synthetic FetchKit testbed. It contains a base source snapshot, four Markdown documentation files, and 15 before/after change cases. Each case contains the changed files and a `labels.json` file identifying the change and the documentation sections labeled as stale.

The cases cover function and parameter renames, removed behavior, changed defaults, required parameters, configuration changes, a prose-level change, and harmless changes. Four cases are negative examples: a local-variable change, a docstring-only change, an added optional parameter, and a private-helper rename.

The split is fixed in `testbed/split.json`: 8 development cases and 7 held-out cases. Development cases are intended for implementation decisions and threshold selection. The held-out cases are reserved for final comparison and are not used for tuning.

The evaluation unit is a documentation section within a case. The same 19 level-two Markdown sections are considered for each held-out case, producing 133 section-level observations. The held-out labels contain 9 positive section observations and 124 negative observations.

## 4. System architecture and implementation

### 4.1 Source-change extraction

The AST-based extractor compares Python source snapshots and produces structured change records. Supported records include changes to functions, parameters, defaults, imports, assignments, and additions or removals. Records retain relevant symbol names, file paths, old and new values, and source locations when available.

JSON snapshots are compared separately. The comparator records changed keys and values and infers a key rename only when exactly one key disappears and one key appears in the same object.

### 4.2 Identifier-search baseline

The baseline extracts identifiers from source-change records and searches the indexed Markdown sections for exact normalized token matches. It provides a simple reference method for the evaluation. A section is a baseline positive when one or more changed identifier tokens match its text.

### 4.3 TF-IDF retrieval

The retrieval component converts each structured source change into a text query and ranks documentation sections using TF-IDF-weighted cosine similarity. Tokenization normalizes case and punctuation and splits snake_case and camelCase identifiers. The implementation uses the Python standard library.

Retrieval identifies potentially related sections. Similarity alone does not confirm that a section is stale.

### 4.4 Rule-based and hybrid decisions

The hybrid component combines structured changes, documentation content, explicit rules, baseline candidates, and TF-IDF retrieval evidence. Rules cover selected documented changes, including function and parameter changes, defaults, required parameters, behavior removal, and configuration changes. Harmless-change suppressors address local-variable changes, docstring/comment-only changes, optional parameters, and private-helper renames.

The decision labels are:
- **stale:** a supported explicit rule matched documented content;
- **review:** baseline or retrieval evidence suggests a relationship, but no explicit rule confirms staleness;
- **not_stale:** no supporting evidence was found, or weaker evidence was suppressed by a harmless-change rule.

### 4.5 Evidence reporting and CLI

The command-line interface runs the pipeline using before, after, and documentation directories. It writes a JSON report and a readable text report. Evidence includes the affected section, decision, explanation, source-change details, applied rules, identifier matches, retrieval scores, and documentation excerpts.

## 5. Evaluation protocol

The baseline and hybrid method were evaluated on the same seven held-out cases and the same fixed documentation-section universe. The evaluation runner validates the 8/7 split, reconstructs each after snapshot, extracts changes, generates predictions, and saves raw predictions and metrics.

The hybrid review threshold was 0.15 for the recorded run. The threshold and rules were not tuned using the held-out labels.

The primary evaluation treats each section in each case as one observation:
- A true positive (TP) is a ground-truth stale section predicted positive.
- A false positive (FP) is a non-stale section predicted positive.
- A false negative (FN) is a stale section predicted negative.
- A true negative (TN) is a non-stale section predicted negative.

Precision is TP / (TP + FP). Recall is TP / (TP + FN). False-positive rate is FP / (FP + TN). Accuracy is (TP + TN) / (TP + FP + FN + TN). A hybrid `review` prediction is not counted as a confirmed stale positive in the primary metrics; a separate review-inclusive result is available in the generated evaluation artifacts.

## 6. Held-out results

The recorded run evaluated 133 section-level observations.

| Metric | Identifier-search baseline | Hybrid rule-and-retrieval |
|---|---:|---:|
| TP | 9 | 8 |
| FP | 22 | 3 |
| FN | 0 | 1 |
| TN | 102 | 121 |
| Precision | 29.0% | 72.7% |
| Recall | 100.0% | 88.9% |
| False-positive rate | 17.7% | 2.4% |
| Accuracy | 83.5% | 97.0% |

The hybrid method produced substantially fewer false positives than the identifier-search baseline: 3 compared with 22. Its precision increased from 29.0% to 72.7%, and its false-positive rate decreased from 17.7% to 2.4%. The hybrid method also produced one false negative, whereas the baseline produced none; recall decreased from 100.0% to 88.9%.

These results suggest that the combination of explicit rules and retrieval improved the usefulness of positive stale-documentation flags on this testbed. The trade-off is that the hybrid method did not identify every positive section found in the ground truth.

## 7. Error analysis

The baseline's 22 false positives show the limitation of relying on exact identifier overlap alone: shared or generic tokens can match documentation sections that are not labeled stale. The hybrid reduced these false positives by requiring stronger rule evidence before assigning the `stale` label and by treating weaker retrieval evidence as `review`.

The hybrid's one false negative indicates that the current explicit rules and retrieval evidence do not capture every labeled stale section. This is consistent with the system's limited rule coverage and its reliance on lexical signals. Prose-level or indirect references can be difficult to associate with a source change when they do not share recognizable terms or match an implemented rule.

The generated `error_analysis.json` contains the concrete false-positive and false-negative section records for the run. Consult that artifact when adding case-specific examples to a presentation; do not infer unrecorded causes for individual errors.

## 8. Limitations

- The dataset contains only 15 controlled synthetic cases, with 7 held out.
- The 133 section observations come from repeated use of the same 19 documentation sections across seven cases; they are not 133 independent real-world projects.
- The current source extractor is Python-oriented.
- JSON comparison does not cover every configuration format.
- TF-IDF captures lexical similarity and can miss paraphrases or indirect references.
- Explicit rules cover a finite set of change patterns.
- Evaluation occurs at the Markdown-section level rather than the sentence or claim level.
- The results do not establish generalization to arbitrary repositories, programming languages, or documentation styles.

## 9. Conclusion and future work

On the controlled held-out FetchKit dataset, the hybrid rule-and-retrieval approach improved precision and reduced false positives compared with the identifier-search baseline, while sacrificing a small amount of recall. The results support the value of combining explicit source-change rules with retrieval evidence rather than relying only on identifier overlap.

Further work could expand language and configuration support, improve handling of paraphrased documentation, evaluate on larger real-world repositories, and integrate the core with a separate GitHub Action. These are future directions, not claims about features implemented in the current project.

## 10. AI-use disclosure

The developer led the development of StaleMate by defining the project requirements, setting priorities, directing the implementation workflow, and making the design and integration decisions. ChatGPT was used as an assistant for planning, implementation support, preparing test and documentation drafts, and investigating issues encountered during development.

The developer personally reviewed the code and proposed changes, ran the project locally, checked test and evaluation outputs, identified missing or incorrect behavior, and made or requested the necessary corrections. ChatGPT also assisted with the GitHub workflow by helping prepare commits and open pull requests under the developer's direction. The developer decided what changes to accept and when work was ready for a pull request or merge, and remains responsible for the final codebase, validation, interpretation of results, and submitted work.

A more detailed activity record is provided in `AI_USE_LOG.md`. This disclosure should be aligned with the exact format required by the course before submission.

## 11. Reproducibility

From a clean checkout, install and validate the project:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
python -m unittest discover -s tests -v
python testbed/check_labels.py
python -m stalemate.evaluate --testbed testbed --output results/evaluation
```

The evaluation outputs are written to `results/evaluation/`: `predictions.json`, `metrics.json`, `metrics.csv`, `error_analysis.json`, and `results.md`.
