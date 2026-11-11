\# Testbed



\## Purpose



This repository contains a controlled dataset for evaluating StaleMate, a tool that identifies outdated documentation after source code and configuration changes.



\## Staleness Rule



A documentation section is considered stale if following it literally would now fail or mislead the reader.



Additive optional parameters, private or internal renames, and changes to code that the documentation never describes are not considered stale.



The documentation files remain identical in every test case. Only the source code and configuration files change.



\## Dataset Structure



\- base/: Original source code, configuration, and documentation.

\- cases/: Individual test cases containing modified files and ground-truth labels.

\- split.json: Development and held-out dataset assignments.

