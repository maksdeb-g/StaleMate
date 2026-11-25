# FetchKit Testbed

## Purpose

This directory contains the controlled FetchKit sample project used to evaluate StaleMate. StaleMate compares a baseline source snapshot with a changed snapshot and identifies documentation sections that may have become outdated.

## Staleness Rule

A documentation section is considered stale when following it literally would fail or mislead the reader after the source or configuration change.

Additive optional parameters, private or internal renames, and changes to code that the documentation does not describe are not considered stale unless they change documented behavior.

The documentation corpus is kept identical across test cases. Each case changes only the relevant source or configuration files.

## Directory Structure

- `base/`: Original FetchKit source code, configuration, and documentation.
- `cases/`: Before/after snapshots for individual labeled changes.
- `split.json`: Development and held-out case assignments (created in the dataset task).
- `check_labels.py`: Dataset label and structure validation (created in the dataset task).

## FetchKit Components

The sample package contains HTTP request helpers, response parsing, configuration loading, and a small in-memory cache lookup helper. It uses Python's standard library and does not require a live service to inspect or validate the testbed.
