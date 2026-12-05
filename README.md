# StaleMate

A deterministic hybrid rule-and-retrieval tool for identifying documentation sections that may be stale after source-code changes.

## Requirements

- Python 3.10 or newer
- No runtime third-party dependencies

## Install

From the repository root, create and activate a virtual environment, then install the local package:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

If PowerShell blocks virtual-environment activation, run the commands using the Python executable inside `.venv\Scripts\python.exe`, or use Git Bash activation:

```bash
source .venv/Scripts/activate
```

## Run

Compare two complete source snapshots against a Markdown documentation directory:

```powershell
stalemate check --before path\to\before --after path\to\after --docs path\to\docs
```

The default output is a readable terminal report. StaleMate also writes:

- `results/evidence_report.json` — complete machine-readable decisions and evidence.
- `results/evidence_report.txt` — human-readable report.

Use `--format json` to print the complete JSON report to stdout. Use `--output-dir` to change where report files are written, and `--threshold` to change the TF-IDF review threshold (default: `0.15`).

## Try the FetchKit testbed

Testbed case `01_rename_timeout` stores only the changed files under its `after/` directory. Use `--after-overlay` to apply those files over the base snapshot before comparing:

```powershell
stalemate check --before testbed\base --after testbed\cases\01_rename_timeout\after --after-overlay --docs testbed\base\docs
```

Try a harmless case as well:

```powershell
stalemate check --before testbed\base --after testbed\cases\12_harmless_local_var\after --after-overlay --docs testbed\base\docs
```

The overlay option is intended for the controlled testbed's partial snapshots. For ordinary projects, provide complete before and after source trees and omit `--after-overlay`.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

StaleMate reports evidence; it does not rewrite documentation or apply fixes automatically.
