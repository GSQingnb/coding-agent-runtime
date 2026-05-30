---
name: code-review
description: Review code for correctness, maintainability, and security.
---

# Code Review

Use this skill when reviewing pull requests, staged changes, or proposed patches.

## Checklist

1. Correctness: Does the change match the stated intent? Are edge cases handled?
2. Safety: Does the change introduce OWASP top-10 vulnerabilities (XSS, SQL injection, command injection)?
3. Maintainability: Are function and variable names clear? Is the logic easy to follow?
4. Consistency: Does the change follow existing project conventions?
5. Tests: Are there tests for the new or modified behavior?
6. Impact: Could this change affect unrelated parts of the system?

## Output Format

- Summary of the change in one sentence.
- Specific issues found (if any), each with file path and line reference.
- Recommendation: approve, request changes, or comment.