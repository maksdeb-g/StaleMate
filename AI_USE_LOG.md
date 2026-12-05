# AI Use Log

This log summarizes how AI assistance was used during StaleMate development. The developer directed the work, made the project decisions, and remained responsible for the codebase and final deliverables.

## Roles and responsibilities

**Developer**
- Defined the project goals, requirements, expected behavior, and acceptance criteria.
- Directed the implementation sequence and chose which tasks to prioritize.
- Reviewed the proposed architecture, implementation plans, generated code, tests, and documentation before accepting changes.
- Ran the project locally, checked outputs, and identified issues or missing behavior that needed correction.
- Made or requested the necessary adjustments, integrated the accepted changes into the project, and decided when work was ready for review or merge.
- Evaluated the results and remains responsible for understanding, validating, and presenting the final system.

**AI assistant (ChatGPT)**
- Acted as a planning, implementation, and review assistant under the developer's direction.
- Helped break requirements into manageable tasks, plan the implementation workflow, and review design choices against the stated project goals.
- Generated initial code, tests, issue descriptions, implementation prompts, and documentation drafts for developer review.
- Reviewed code and test output, helped investigate reported failures, and proposed fixes or follow-up changes.
- Helped interpret evaluation metrics and prepare explanations of the results and limitations.

## Development activity record

| Period | AI assistance | Developer direction, review, and validation |
|---|---|---|
| 2026-11-25 to 2026-12-05 | Helped plan the task sequence and GitHub workflow; drafted issue descriptions and implementation prompts; generated and reviewed code/test drafts for AST-based change extraction, the identifier-search baseline, TF-IDF retrieval, hybrid decisions, evidence reports, CLI integration, and held-out evaluation. | Set the requirements and priorities, reviewed the proposed designs and generated changes, ran the code and tests locally, identified problems, requested or made corrections, and decided when pull requests were ready to merge. |
| 2026-12-05 | Helped diagnose the evaluation CSV field mismatch, propose the regression test and correction, review the evaluation workflow, interpret the reported metrics, and draft project documentation and report material. | Ran the test suite and evaluation locally, reported the CSV error for investigation, reran validation after the correction, and confirmed the reported results: 74 tests passed, dataset validation passed, and seven held-out cases were evaluated. |

## Disclosure notes

- AI assistance included planning, code and test generation, code review, debugging support, and documentation drafting. It was not limited to proofreading.
- Generated code and suggestions were treated as drafts for the developer to inspect, test, modify, or reject; they were not accepted automatically.
- The developer controlled the project direction and integration decisions and is responsible for the final implementation.
- The held-out metrics recorded in the report came from the developer's local evaluation run. AI assistance helped interpret and document those results.
- This log should be updated if additional material AI assistance is used and adapted to any specific disclosure format required by the course.
