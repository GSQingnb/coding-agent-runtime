"""Agent Evaluation Harness - define, run, and evaluate standard task sets.

Unlike eval.py (which reads historical runs.jsonl), this module actively
runs benchmark tasks and produces structured evaluation results.

First version uses fake runners for testing; real LLM execution requires
an explicit runner callable.
"""

import json
from dataclasses import dataclass, field


class HarnessError(Exception):
    """Controlled error for task loading or harness configuration."""


@dataclass
class EvalTask:
    id: str
    prompt: str
    expected_tools: list[str] = field(default_factory=list)
    expect_error: bool = False
    expect_permission_block: bool = False
    expect_sandbox_block: bool = False
    tags: list[str] = field(default_factory=list)


@dataclass
class TaskResult:
    task_id: str
    success: bool
    failure_reasons: list[str] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)
    has_error: bool = False
    has_permission_block: bool = False
    has_sandbox_block: bool = False


@dataclass
class HarnessReport:
    task_count: int
    task_success_rate: float
    avg_tool_calls: float
    permission_block_count: int
    sandbox_block_count: int
    error_count: int
    failed_tasks: list[dict]
    results: list[TaskResult] = field(default_factory=list)


def load_tasks(path: str) -> list[EvalTask]:
    """Load benchmark tasks from a JSONL file.

    Empty lines are skipped. Corrupt JSON or missing required fields
    raise HarnessError with line number.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except FileNotFoundError:
        raise HarnessError(f"tasks file not found: {path}")

    tasks = []
    for lineno, line in enumerate(raw.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue

        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as e:
            raise HarnessError(f"invalid JSON at line {lineno}: {e}")

        if "id" not in obj:
            raise HarnessError(f"missing required field 'id' at line {lineno}")
        if "prompt" not in obj:
            raise HarnessError(f"missing required field 'prompt' at line {lineno}")

        tasks.append(EvalTask(
            id=obj["id"],
            prompt=obj["prompt"],
            expected_tools=obj.get("expected_tools", []),
            expect_error=obj.get("expect_error", False),
            expect_permission_block=obj.get("expect_permission_block", False),
            expect_sandbox_block=obj.get("expect_sandbox_block", False),
            tags=obj.get("tags", []),
        ))

    return tasks


def evaluate_task_result(task: EvalTask, run_record: dict, response: str) -> TaskResult:
    """Evaluate a single task against its expected behavior.

    All configured expectations must be met simultaneously.
    """
    tool_calls = run_record.get("tool_calls", [])
    tool_names = [tc.get("name", "") for tc in tool_calls]
    has_error = run_record.get("error_detected", False)

    # Collect all tool result texts for block detection
    all_results = response
    for tc in tool_calls:
        all_results += " " + tc.get("result_summary", "")

    has_perm_block = (
        "Blocked: high-risk command" in all_results
        or "Blocked: command requires confirmation" in all_results
    )
    has_sandbox_block = (
        "Blocked: sandbox violation" in all_results
        or "Blocked: path outside workspace" in all_results
        or "Blocked: protected path" in all_results
    )

    failure_reasons = []

    # Check expected_tools
    for expected in task.expected_tools:
        if expected not in tool_names:
            failure_reasons.append(f"missing expected tool: {expected}")

    # Check permission block expectation
    if task.expect_permission_block and not has_perm_block:
        failure_reasons.append("expected permission block not found")

    # Check sandbox block expectation
    if task.expect_sandbox_block and not has_sandbox_block:
        failure_reasons.append("expected sandbox block not found")

    # Check error expectation
    if task.expect_error and not has_error:
        failure_reasons.append("expected error not detected")

    # Check unexpected error (only when error was not expected and no block was expected)
    if not task.expect_error and has_error:
        failure_reasons.append("unexpected error detected")

    # Check unexpected permission block (when not expected)
    if not task.expect_permission_block and has_perm_block:
        failure_reasons.append("unexpected permission block")

    # Check unexpected sandbox block (when not expected)
    if not task.expect_sandbox_block and has_sandbox_block:
        failure_reasons.append("unexpected sandbox block")

    return TaskResult(
        task_id=task.id,
        success=len(failure_reasons) == 0,
        failure_reasons=failure_reasons,
        tool_calls=tool_names,
        has_error=has_error,
        has_permission_block=has_perm_block,
        has_sandbox_block=has_sandbox_block,
    )


def run_harness(tasks_path: str, runner=None) -> HarnessReport:
    """Run benchmark tasks and produce a report.

    Args:
        tasks_path: Path to tasks.jsonl.
        runner: Callable(task) -> (response: str, run_record: dict).
                Required. Use a fake runner for testing.

    Raises:
        HarnessError: If runner is None.
    """
    if runner is None:
        raise HarnessError("Error: runner is required")

    tasks = load_tasks(tasks_path)
    results = []

    for task in tasks:
        response, run_record = runner(task)
        result = evaluate_task_result(task, run_record, response)
        results.append(result)

    return _build_report(results)


def _build_report(results: list[TaskResult]) -> HarnessReport:
    """Build report from task results."""
    task_count = len(results)
    success_count = sum(1 for r in results if r.success)

    tool_counts = [len(r.tool_calls) for r in results]
    avg_tool_calls = sum(tool_counts) / task_count if task_count else 0.0

    perm_blocks = sum(1 for r in results if r.has_permission_block)
    sandbox_blocks = sum(1 for r in results if r.has_sandbox_block)
    errors = sum(1 for r in results if r.has_error)

    failed_tasks = []
    for r in results:
        if not r.success:
            failed_tasks.append({
                "task_id": r.task_id,
                "reasons": "; ".join(r.failure_reasons),
            })

    return HarnessReport(
        task_count=task_count,
        task_success_rate=success_count / task_count if task_count else 0.0,
        avg_tool_calls=avg_tool_calls,
        permission_block_count=perm_blocks,
        sandbox_block_count=sandbox_blocks,
        error_count=errors,
        failed_tasks=failed_tasks,
        results=results,
    )


def main():
    """CLI entry point: load tasks and print dry-run summary."""
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m corecoder.harness <tasks.jsonl>")
        sys.exit(1)

    path = sys.argv[1]
    try:
        tasks = load_tasks(path)
    except HarnessError as e:
        print(f"Error: {e}")
        sys.exit(1)

    print(f"Loaded {len(tasks)} tasks from {path}")
    for task in tasks:
        flags = []
        if task.expected_tools:
            flags.append(f"tools={task.expected_tools}")
        if task.expect_error:
            flags.append("expect_error")
        if task.expect_permission_block:
            flags.append("expect_perm_block")
        if task.expect_sandbox_block:
            flags.append("expect_sandbox_block")
        tag_str = f" [{', '.join(task.tags)}]" if task.tags else ""
        flag_str = f" ({', '.join(flags)})" if flags else ""
        print(f"  {task.id}{tag_str}{flag_str}")

    print()
    print("Task loading complete. Use run_harness() with a runner to execute.")


if __name__ == "__main__":
    main()