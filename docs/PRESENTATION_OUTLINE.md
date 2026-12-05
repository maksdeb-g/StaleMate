# StaleMate Presentation Outline

This outline is based on the implemented project and the recorded held-out evaluation. Adjust the slide count and formatting to the course presentation requirements.

## Slide 1 — Title
- StaleMate
- A Hybrid Rule-and-Retrieval Approach to Stale Documentation
- Author and course details

## Slide 2 — Problem and motivation
- Source code changes over time.
- Documentation may remain unchanged and become outdated.
- Identifier matching alone can produce false positives and miss related wording.

## Slide 3 — Objective and scope
- Identify Markdown documentation sections that may be stale after Python or JSON source changes.
- Produce evidence for developer review.
- Clarify that StaleMate flags potential issues; it does not automatically repair documentation.

## Slide 4 — Dataset
- Synthetic FetchKit testbed.
- 15 labeled cases: 8 development and 7 held-out.
- Four harmless negative cases.
- Four Markdown documents and a fixed set of 19 documentation sections.

## Slide 5 — System architecture
- Before/after snapshots.
- AST-based Python change extraction and JSON configuration comparison.
- Identifier-search baseline.
- TF-IDF retrieval.
- Rule-based and hybrid decision layer.
- Evidence report.

## Slide 6 — Hybrid decisions
- `stale`: explicit rule matched documented content.
- `review`: baseline or retrieval evidence without explicit confirmation.
- `not_stale`: no evidence or harmless-change suppression.
- Similarity is a discovery signal, not proof of staleness.

## Slide 7 — Evaluation protocol
- Compare baseline and hybrid on the same seven held-out cases.
- 19 sections per case; 133 section-level observations.
- Explain TP, FP, FN, TN, precision, recall, and false-positive rate.
- State that the 0.15 threshold was fixed for the recorded run and not tuned on held-out labels.

## Slide 8 — Results
| Metric | Baseline | Hybrid |
|---|---:|---:|
| TP | 9 | 8 |
| FP | 22 | 3 |
| FN | 0 | 1 |
| TN | 102 | 121 |
| Precision | 29.0% | 72.7% |
| Recall | 100.0% | 88.9% |
| False-positive rate | 17.7% | 2.4% |

Main interpretation: the hybrid produced fewer false positives and higher precision on this testbed, while missing one positive section.

## Slide 9 — Limitations and conclusion
- Small synthetic dataset; only seven held-out cases.
- Python-focused extraction, JSON configuration support, lexical retrieval, finite rules, section-level evaluation.
- Results do not establish generalization to arbitrary repositories.
- The hybrid approach improved the precision/false-positive trade-off on the controlled testbed.
- Future work: broader language support, stronger prose-level matching, larger real-world evaluation, and a separate GitHub Action.

## Presenter reminders
- Do not describe future GitHub Action integration as an implemented feature.
- Do not call `review` a confirmed stale result.
- Do not claim that StaleMate automatically fixes documentation.
- Keep the held-out dataset size and limitations visible when discussing the metrics.
