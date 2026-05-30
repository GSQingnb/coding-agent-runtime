---
name: refactor
description: Plan and execute small, safe refactors.
---

# Refactor

Use this skill when restructuring existing code without changing external behavior.

## Steps

1. Identify the specific code to refactor and state the goal (e.g., reduce duplication, improve naming).
2. Confirm existing test coverage for the affected code paths.
3. Plan the refactor in small, reversible steps.
4. Make one change at a time, running tests after each step.
5. If a step fails, revert it before proceeding.
6. Verify all tests pass after the full refactor.

## Constraints

- Do not mix refactoring with feature changes in the same step.
- Do not change public API signatures unless explicitly requested.
- Keep commit history clean by grouping related refactor steps.