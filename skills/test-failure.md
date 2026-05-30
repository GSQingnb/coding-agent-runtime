---
name: test-failure
description: Analyze failing tests and identify root causes.
---

# Test Failure Analysis

Use this skill when one or more tests are failing and the cause is not obvious.

## Steps

1. Run the failing tests in isolation to confirm the failure.
2. Read the assertion error or exception message carefully.
3. Check whether the test expectation or the production code is wrong.
4. Look for recent changes that could have introduced the failure.
5. If the failure is intermittent, check for race conditions or test order dependencies.
6. Propose a fix and run the test again.

## Notes

- Do not skip or delete failing tests without understanding the root cause.
- If a test was always passing and suddenly fails, prioritize checking recent diffs.
- Consider whether the test itself has a bug (false positive).