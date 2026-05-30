---
name: python-debug
description: Diagnose Python errors and propose minimal fixes.
---

# Python Debug

Use this skill when the task involves Python exceptions, failing tests, import errors, or runtime errors.

## Steps

1. Reproduce the error with the smallest possible command.
2. Read the full traceback, noting the exception type and message.
3. Identify the first project file referenced in the traceback.
4. Understand the root cause before making any changes.
5. Make the smallest targeted change that addresses the cause.
6. Run the relevant test or reproduction command to verify the fix.

## Notes

- Do not add broad exception handlers unless specifically required.
- Prefer fixing the caller over silencing the callee.
- If the error is in a third-party library, consider version pinning or a targeted workaround.