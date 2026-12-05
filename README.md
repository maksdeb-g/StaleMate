# StaleMate

StaleMate is a deterministic, hybrid rule-and-retrieval tool that identifies Markdown documentation sections that may have become outdated after source-code changes. It is intended for developers and maintainers who need help reviewing documentation after a code update.

StaleMate is an advisory checker: it reports evidence and candidate sections for human review. It does **not** rewrite documentation, apply fixes, or guarantee that every stale statement will be detected.

## Problem and objective

Documentation can drift when functions, parameters, defaults, configuration keys, or documented behavior change while the corresponding Markdown content remains unchanged. Simple identifier matching can find direct references, but it can also produce many false positives and miss related wording that does not reuse the same identifier.

The project explores whether combining structured source-change extraction, deterministic rules, and lexical retrieval can provide more useful documentation-staleness signals than an identifier-search baseline.

## Scope

The current implementation supports:

- Before-and-after Python source snapshots.
- JSON configuration snapshot comparison.
- Markdown documentation organized into level-two (`##`) sections.
- Section-level classifications: `stale`, `review`, and `not_stale`.
- Machine-readable JSON and human-readable text evidence reports.
- A controlled FetchKit testbed with 15 labeled cases and a fixed development/held-out split.

It is not a general semantic understanding system. The current extractor is Python-oriented, retrieval is lexical rather than embedding-based, and rules cover a finite set of change patterns.

## How it works

1. **AST-based change extraction** compares Python snapshots and emits structured records for supported source changes, including function and parameter changes, defaults, imports, assignments, and additions/removals.
2. **JSON configuration comparison** detects changed configuration values and keys. A key rename is inferred only when exactly one key disappears and one key appears in the same JSON object.
3. **Identifier-search baseline** searches documentation sections for exact normalized identifier-token matches. This is the comparison baseline, not the final decision system.
4. **TF-IDF retrieval** builds a query from each source-change record and ranks documentation sections using TF-IDF-weighted cosine similarity.
5. **Rule-based and hybrid decisions** apply explicit rules when structured changes are matched to content in a section. Harmless-change suppressors prevent weaker evidence from becoming a stale flag. Retrieval or baseline evidence alone leads to `review`, not an automatic stale decision.
6. **Evidence reporting** records the decision, rationale, related changes, applied rules, matched identifiers, retrieval evidence, and documentation excerpts.

### Decision labels

| Label | Meaning |
|---|---|
| `stale` | A supported explicit rule matched a documented change pattern in the section. |
| `review` | Baseline or retrieval evidence suggests the section may be related, but no explicit stale rule confirms it. |
| `not_stale` | No supporting evidence was found, or a harmless-change rule suppressed weaker evidence. |

Confidence labels in the report are descriptive evidence levels, not calibrated probabilities.

## Requirements

- Python 3.10 or newer.
- No runtime third-party dependencies. Packaging uses setuptools through the build system.

## Installation

Clone the repository, then create and activate a virtual environment.

**Windows PowerShell**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

If PowerShell blocks activation, run commands using `.venv\Scripts\python.exe`, or activate from Git Bash:

```bash
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Confirm the CLI is available:

```bash
stalemate --help
stalemate check --help
```

## CLI usage

Provide two **complete** source snapshot directories and a directory containing Markdown documentation:

```powershell
stalemate check --before path\to\before --after path\to\after --docs path\to\docs
```

The command accepts Python (`.py`) and JSON (`.json`) source/configuration files and Markdown (`.md`) documentation files. Documentation is indexed by level-two headings.

Options:

| Option | Description |
|---|---|
| `--before` | Required directory containing the earlier snapshot. |
| `--after` | Required directory containing the later snapshot. |
| `--docs` | Required directory containing Markdown documentation. |
| `--format text\|json` | Select terminal output format; defaults to `text`. The alias `--output-format` is also accepted. |
| `--output-dir` | Output directory for both evidence reports; defaults to `results`. |
| `--threshold` | TF-IDF review threshold from 0.0 to 1.0; defaults to `0.15`. |
| `--after-overlay` | Treat the after directory as a partial overlay on the before snapshot. Intended for the controlled testbed. |

Example using the included stale case:

```powershell
stalemate check --before testbed\base --after testbed\cases\01_rename_timeout\after --after-overlay --docs testbed\base\docs
```

Example using a harmless change:

```powershell
stalemate check --before testbed\base --after testbed\cases\12_harmless_local_var\after --after-overlay --docs testbed\base\docs
```

The testbed's `after/` folders contain only changed files, so these examples require `--after-overlay`. For normal use, provide complete before and after snapshots and omit that flag.

Each successful CLI run writes:

- `results/evidence_report.json` — complete structured evidence and decisions.
- `results/evidence_report.txt` — readable summary and section-level details.

Use `--format json` to print the JSON report to standard output. The two report files are still written.

## Evaluation

The controlled FetchKit testbed contains 15 labeled cases: 8 development cases and 7 held-out cases. Four cases are harmless negative examples. The evaluation runner validates the fixed split and evaluates the held-out cases only.

Run the dataset validator:

```powershell
python testbed/check_labels.py
```

Run the test suite:

```powershell
python -m unittest discover -s tests -v
```

Run the baseline-versus-hybrid held-out evaluation:

```powershell
python -m stalemate.evaluate --testbed testbed --output results/evaluation
```

The primary evaluation unit is one documentation section in one held-out case. The fixed universe contains 19 Markdown sections per case, giving 133 section observations across 7 held-out cases. A section is a ground-truth positive when it appears in that case's `stale_sections` labels. The baseline predicts positive when identifier search returns the section. The hybrid predicts positive only for a final `stale` classification; `review` is not counted as a confirmed stale prediction.

### Held-out results

The following results are from the recorded evaluation run using the default hybrid review threshold of 0.15.

| Metric | Identifier baseline | Hybrid |
|---|---:|---:|
| True positives | 9 | 8 |
| False positives | 22 | 3 |
| False negatives | 0 | 1 |
| True negatives | 102 | 121 |
| Precision | 29.0% | 72.7% |
| Recall | 100.0% | 88.9% |
| False-positive rate | 17.7% | 2.4% |
| Accuracy | 83.5% | 97.0% |

On this held-out set, the hybrid reduced false positives from 22 to 3 and improved precision from 29.0% to 72.7%. It also missed one positive section, so recall decreased from 100.0% to 88.9%. These results show a stronger precision/false-positive trade-off on this controlled dataset; they do not establish general performance on arbitrary repositories.

The evaluation command writes the following files under the selected output directory:

- `predictions.json` — per-case ground truth, extracted changes, baseline predictions, and hybrid decisions.
- `metrics.json` — protocol, fixed section universe, confusion counts, and aggregate/per-case metrics.
- `metrics.csv` — tabular metrics.
- `error_analysis.json` — false-positive and false-negative sections with evidence.
- `results.md` — concise result tables, error list, and limitations.

Generated results are not committed by default.

## Limitations

- Python AST extraction does not support arbitrary programming languages.
- The JSON comparator handles JSON files, not every possible configuration format.
- Retrieval is based on lexical TF-IDF similarity. It can miss paraphrases and indirect prose references.
- Explicit rules cover selected change patterns and can miss cases outside those patterns.
- The system evaluates Markdown level-two sections, not individual sentences or claims.
- The testbed is small and synthetic. Seven held-out cases are insufficient to support broad generalization claims.
- A `review` or `stale` label is a signal for human inspection, not proof that documentation is incorrect.

## Project report and presentation

- [Final project report draft](docs/FINAL_REPORT.md)
- [Presentation outline](docs/PRESENTATION_OUTLINE.md)

The report and outline summarize implemented features and the recorded evaluation. Review them against the course rubric and update any required author, course, or formatting details before submission.

## Project structure

```text
stalemate/       Core extraction, baseline, retrieval, hybrid, CLI, reports, evaluation
tests/           Unit and integration tests
testbed/         Synthetic FetchKit snapshots, docs, labels, and fixed split
docs/            Project report and presentation notes
AI_USE_LOG.md    Record of AI assistance used during development
```

## Future work

Potential extensions include broader language support, richer configuration formats, stronger handling of paraphrased documentation, evaluation on larger real-world repositories, and a separate GitHub Action wrapper. These are future directions and are not part of the current implemented core.

## AI-use disclosure

AI assistance was used during development for planning, implementation support, code and test generation, debugging, documentation drafting, and review of project materials. The project author remains responsible for the final design, integration, validation, interpretation of results, and submitted work. See [AI_USE_LOG.md](AI_USE_LOG.md) for the development record. Adapt the final report disclosure to the exact format required by the course.

## Install from Git

Once the repository is publicly available, StaleMate can be installed directly from Git without copying its source files into another project.

Install the current default branch:

```bash
python -m pip install "git+https://github.com/maksdeb-g/StaleMate.git"
```

For a reproducible installation, use a release tag after it has been published:

```bash
python -m pip install "git+https://github.com/maksdeb-g/StaleMate.git@v0.1.0"
```

Verify the installed command:

```bash
stalemate --help
stalemate check --help
```

Run these commands from a directory outside the StaleMate checkout to confirm the console script is installed in the active Python environment. The tagged installation example becomes available after the corresponding release tag is created. The project does not currently publish a package to PyPI.

## Versioning

StaleMate uses semantic versioning for releases. The initial public release is planned as `v0.1.0`, indicating an initial, pre-1.0 interface that may change. Release tags should point to reviewed commits that pass the documented tests and representative end-to-end checks. Consumers who need reproducible installs should pin a tag rather than install the moving default branch.

## Contributing and support

- Read [CONTRIBUTING.md](CONTRIBUTING.md) before proposing changes.
- Read [SUPPORT.md](SUPPORT.md) for bug reports, questions, and usage help.
- Read [SECURITY.md](SECURITY.md) for responsible vulnerability reporting.

## License

The repository's license must be selected and added before public release. Until a license file is present, do not assume that the source code is available for reuse or redistribution.
