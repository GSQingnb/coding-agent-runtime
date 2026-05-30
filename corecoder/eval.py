"""Lightweight evaluation for the Coding Agent Runtime.

Reads existing runs.jsonl and memory.json to compute engineering metrics
without invoking LLMs. Pure read-only, never creates or modifies files.

Metrics:
  run_count        - number of recorded runs
  avg_tool_calls   - average tool calls per run
  error_rate       - fraction of runs with error_detected=True
  permission_block_count - count of "Blocked:" in tool result summaries
                           (approximate, based on trace summary fields)
  trace_completeness - fraction of runs with all required fields present
  memory_update_count  - number of task_history entries in memory.json
  skill_count      - number of discovered skills
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

_REQUIRED_FIELDS = [
    "run_id",
    "timestamp",
    "user_task",
    "tool_calls",
    "changed_files",
    "error_detected",
    "final_response_summary",
    "duration_seconds",
]


@dataclass
class EvalResult:
    run_count: int = 0
    avg_tool_calls: float = 0.0
    error_rate: float = 0.0
    permission_block_count: int = 0
    trace_completeness: float = 1.0
    memory_update_count: int = 0
    skill_count: int = 0
    details: dict = field(default_factory=dict)


def _read_runs(path: str) -> list[dict]:
    """Read valid JSON lines from runs.jsonl."""
    p = Path(path)
    if not p.exists():
        return []

    runs = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            try:
                runs.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                continue
    return runs


def evaluate(
    runs_path: str = ".corecoder/runs/runs.jsonl",
    memory_path: str = ".corecoder/memory/memory.json",
    skills_paths: list[str] | None = None,
) -> EvalResult:
    """Compute evaluation metrics from existing data files."""

    runs = _read_runs(runs_path)
    run_count = len(runs)

    # avg_tool_calls
    tool_counts = [len(r.get("tool_calls", [])) for r in runs]
    avg_tool_calls = sum(tool_counts) / run_count if run_count else 0.0

    # error_rate
    error_count = sum(1 for r in runs if r.get("error_detected"))
    error_rate = error_count / run_count if run_count else 0.0

    # permission_block_count (approximate, based on trace summary)
    blocks = 0
    for r in runs:
        for tc in r.get("tool_calls", []):
            if "Blocked:" in tc.get("result_summary", ""):
                blocks += 1

    # trace_completeness
    complete = 0
    for r in runs:
        if all(k in r and r[k] is not None for k in _REQUIRED_FIELDS):
            complete += 1
    trace_completeness = complete / run_count if run_count else 1.0

    # memory_update_count
    memory_update_count = 0
    mp = Path(memory_path)
    if mp.exists():
        try:
            with open(mp, "r", encoding="utf-8") as f:
                data = json.load(f)
            memory_update_count = len(data.get("task_history", []))
        except (json.JSONDecodeError, KeyError):
            pass

    # skill_count
    skill_count = 0
    if skills_paths is not None:
        from .skills import discover_skills
        skill_count = len(discover_skills(paths=skills_paths))
    else:
        from .skills import discover_skills
        skill_count = len(discover_skills())

    detail_lines = [
        f"run_count: {run_count}",
        f"avg_tool_calls: {avg_tool_calls:.2f}",
        f"error_rate: {error_rate:.2%}",
        f"permission_block_count: {blocks}",
        f"trace_completeness: {trace_completeness:.2%}",
        f"memory_update_count: {memory_update_count}",
        f"skill_count: {skill_count}",
    ]

    return EvalResult(
        run_count=run_count,
        avg_tool_calls=avg_tool_calls,
        error_rate=error_rate,
        permission_block_count=blocks,
        trace_completeness=trace_completeness,
        memory_update_count=memory_update_count,
        skill_count=skill_count,
        details={"lines": detail_lines},
    )


def main():
    """Print evaluation metrics to stdout."""
    result = evaluate()
    for line in result.details.get("lines", []):
        print(line)


if __name__ == "__main__":
    main()