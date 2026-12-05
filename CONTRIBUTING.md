# Contributing

Thank you for considering a contribution to StaleMate.

## Before opening a change

1. Open or find an issue describing the bug or proposed improvement.
2. Keep changes focused and explain the behavior they are intended to change.
3. Avoid adding runtime dependencies unless there is a clear need and the trade-off is documented.
4. Do not include credentials, personal data, private repository content, or generated result files.
5. Keep the FetchKit testbed synthetic. New test cases should include clear labels and update the dataset validator and fixed split when appropriate.

## Development setup

StaleMate requires Python 3.10 or newer.

```bash
python -m venv .venv
python -m pip install --upgrade pip
python -m pip install -e .
python -m unittest discover -s tests -v
python testbed/check_labels.py
```

Run the held-out evaluation when a change can affect extraction, retrieval, decisions, or evaluation behavior:

```bash
python -m stalemate.evaluate --testbed testbed --output results/evaluation
```

Do not tune implementation rules or thresholds against the held-out labels. Use development cases for implementation decisions and preserve the held-out split for evaluation.

## Pull requests

- Explain the problem and the intended change.
- Summarize implementation details and any behavior changes.
- Include tests for new behavior and regression cases for bug fixes.
- Report the commands you ran and their outcomes.
- Update the README or other documentation when user-facing behavior changes.
- State known limitations or cases that remain unsupported.

## Project principles

- Keep results deterministic where practical.
- Prefer explicit, auditable evidence over unsupported claims of semantic understanding.
- Treat `stale` and `review` results as advisory signals for human inspection.
- Do not add automatic documentation rewriting or repair without a separately discussed design and explicit approval.
