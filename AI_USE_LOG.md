# AI Use Log

This log summarizes how AI assistance was used during StaleMate development. The developer led the project, reviewed the code, validated the implementation, and made the final technical and integration decisions.

## Roles and responsibilities

**Developer**
- Defined the project goals, requirements, expected behavior, and acceptance criteria.
- Directed the implementation sequence and chose which tasks to prioritize.
- Reviewed the code, tests, and documentation changes before accepting them.
- Ran the project locally, checked outputs, and identified issues or missing behavior that needed correction.
- Made or requested the necessary adjustments and decided when work was ready for a pull request or merge.
- Evaluated the results and remains responsible for understanding, validating, and presenting the final system.

**AI assistant (ChatGPT)**
- Assisted with planning tasks, organizing the implementation workflow, and discussing design approaches.
- Helped generate implementation drafts, tests, issue descriptions, prompts, and documentation for the developer to inspect and use as appropriate.
- Helped investigate errors reported by the developer and suggest possible corrections.
- Assisted with GitHub workflow tasks, including preparing commit changes and messages and creating/opening pull requests under the developer's direction.
- Helped interpret evaluation metrics and prepare explanations of the results and limitations.

## Development activity record

| Period | AI assistance | Developer direction, review, and validation |
|---|---|---|
| 2026-11-25 to 2026-12-05 | Helped plan the task sequence and GitHub workflow; drafted issue descriptions and implementation prompts; assisted with implementation and test drafts for AST-based change extraction, the identifier-search baseline, TF-IDF retrieval, hybrid decisions, evidence reports, CLI integration, and held-out evaluation. Also assisted with preparing commits and opening pull requests. | Set the requirements and priorities, reviewed the code and proposed changes, ran the code and tests locally, identified problems, requested or made corrections, and decided when pull requests were ready to open or merge. |
| 2026-12-05 | Helped investigate the evaluation CSV field mismatch, suggest a regression test and correction, interpret the reported metrics, draft project documentation and report material, and prepare public-repository guidance (README installation/release notes, contribution, support, and security policies, and ignore rules). | Ran the test suite and evaluation locally, reported the CSV error for investigation, reviewed the correction, reran validation, and confirmed the reported results: 74 tests passed, dataset validation passed, and seven held-out cases were evaluated. For the public-readiness changes, the developer must review the new guidance and perform the local full-history safety scan and clean-environment installation checks. |

## Disclosure notes

- AI assistance included planning, implementation support, test and documentation drafting, troubleshooting suggestions, and GitHub workflow assistance. It was not limited to proofreading.
- The developer reviewed the code and decided which suggestions or changes to accept, modify, or reject. AI assistance did not replace the developer's code review or validation.
- AI was also used as an assistant for preparing commits and opening pull requests; the developer directed this workflow and made the decisions about readiness and merging.
- The developer controlled the project direction and integration decisions and is responsible for the final implementation.
- The held-out metrics recorded in the report came from the developer's local evaluation run. AI assistance helped interpret and document those results.
- This log should be updated if additional material AI assistance is used and adapted to any specific disclosure format required by the course.
