"""Tests for evaluation module."""

import json

from corecoder.eval import evaluate, EvalResult
from corecoder.trace import RunRecorder
from corecoder.memory import Memory
from corecoder.skills import discover_skills


def _write_run(recorder: RunRecorder, user_task: str, tool_calls: list[dict],
               changed_files: list[str], error_detected: bool, final_response: str,
               missing_fields: list[str] | None = None):
    """Helper to write a run via RunRecorder then optionally strip fields."""
    run_id = recorder.start_run(user_task)
    for tc in tool_calls:
        recorder.record_tool_call(run_id, tc["name"], tc.get("arguments", {}), tc.get("result", ""))
    recorder.end_run(run_id, changed_files, error_detected, final_response)


def _write_raw_line(path: str, line: str):
    """Append a raw line to JSONL."""
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def test_eval_empty_runs_returns_zeros(tmp_path):
    """No runs file should return zero counts."""
    result = evaluate(runs_path=str(tmp_path / "nonexistent.jsonl"),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 0
    assert result.avg_tool_calls == 0.0
    assert result.error_rate == 0.0
    assert result.trace_completeness == 1.0


def test_eval_count_runs_correctly(tmp_path):
    """Should count valid runs."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    for i in range(3):
        _write_run(recorder, f"task {i}", [], [], False, f"done {i}")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 3


def test_eval_avg_tool_calls(tmp_path):
    """Should compute average tool calls correctly."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    _write_run(recorder, "task 0", [], [], False, "done")
    _write_run(recorder, "task 1", [
        {"name": "read_file", "arguments": {"file_path": "a.py"}, "result": "content"},
        {"name": "edit_file", "arguments": {"file_path": "a.py"}, "result": "ok"},
        {"name": "bash", "arguments": {"command": "pytest"}, "result": "passed"},
    ], ["a.py"], False, "done")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 2
    assert result.avg_tool_calls == 1.5


def test_eval_error_rate(tmp_path):
    """Should compute error rate correctly."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    _write_run(recorder, "task ok", [], [], False, "done")
    _write_run(recorder, "task fail", [], [], True, "error")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 2
    assert result.error_rate == 0.5


def test_eval_permission_block_count(tmp_path):
    """Should count Blocked: occurrences in tool result summaries."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    run_id = recorder.start_run("task")
    recorder.record_tool_call(run_id, "bash", {"command": "rm -rf /tmp"},
                              "Blocked: high-risk command. Reason: force recursive delete")
    recorder.end_run(run_id, [], False, "blocked command")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 1
    assert result.permission_block_count == 1


def test_eval_trace_completeness_all_present(tmp_path):
    """Runs with all required fields should have 100% completeness."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    _write_run(recorder, "task", [], [], False, "done")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 1
    assert result.trace_completeness == 1.0


def test_eval_trace_completeness_missing_fields(tmp_path):
    """Runs with missing fields should reduce completeness."""
    runs_path = tmp_path / "runs.jsonl"

    # Write one valid run
    recorder = RunRecorder(path=str(runs_path))
    _write_run(recorder, "task ok", [], [], False, "done")

    # Append a run with a missing field
    _write_raw_line(str(runs_path), json.dumps({
        "run_id": "bad",
        "timestamp": "2025-01-01 00:00:00",
        "user_task": "incomplete",
        # tool_calls missing
        "changed_files": [],
        "error_detected": False,
        "final_response_summary": "test",
        "duration_seconds": 0.5,
    }))

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 2
    assert result.trace_completeness == 0.5


def test_eval_memory_update_count(tmp_path):
    """Should count task_history entries from memory.json."""
    memory_path = tmp_path / "memory.json"
    memory = Memory(path=str(memory_path))

    memory.update("task 1", "response 1", ["a.py"], False)
    memory.update("task 2", "response 2", ["b.py"], True)

    result = evaluate(runs_path=str(tmp_path / "nonexistent.jsonl"),
                      memory_path=str(memory_path),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.memory_update_count == 2


def test_eval_skill_count(tmp_path):
    """Should count discovered skills."""
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    (skills_dir / "a.md").write_text("---\nname: a\ndescription: First.\n---\n\nBody.", encoding="utf-8")
    (skills_dir / "b.md").write_text("---\nname: b\ndescription: Second.\n---\n\nBody.", encoding="utf-8")

    result = evaluate(runs_path=str(tmp_path / "nonexistent.jsonl"),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(skills_dir)])

    assert result.skill_count == 2


def test_eval_no_crash_on_missing_files(tmp_path):
    """Missing runs and memory files should not crash."""
    result = evaluate(
        runs_path=str(tmp_path / "runs.jsonl"),
        memory_path=str(tmp_path / "memory.json"),
        skills_paths=[str(tmp_path / "skills")],
    )

    assert result.run_count == 0
    assert result.memory_update_count == 0
    assert result.avg_tool_calls == 0.0
    assert result.error_rate == 0.0
    assert result.trace_completeness == 1.0


def test_eval_skips_corrupt_jsonl_lines(tmp_path):
    """Corrupt JSONL lines should be skipped without crashing."""
    runs_path = tmp_path / "runs.jsonl"

    # Write a valid run
    recorder = RunRecorder(path=str(runs_path))
    _write_run(recorder, "valid task", [], [], False, "done")

    # Append a corrupt line
    _write_raw_line(str(runs_path), "not valid json")

    # Append another valid run
    recorder2 = RunRecorder(path=str(runs_path))
    _write_run(recorder2, "another task", [], [], False, "done again")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.run_count == 2


def test_eval_trace_completeness_handles_false_and_zero(tmp_path):
    """Fields with False, 0, [] should not be treated as missing."""
    runs_path = tmp_path / "runs.jsonl"

    recorder = RunRecorder(path=str(runs_path))
    _write_run(recorder, "task", [], [], False, "done")

    # Verify fields: error_detected=False, tool_calls=[], changed_files=[], duration_seconds=0+ are all valid
    with open(runs_path, "r") as f:
        data = json.loads(f.readline())
        assert data["error_detected"] is False
        assert data["tool_calls"] == []
        assert data["changed_files"] == []
        assert data["duration_seconds"] is not None

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.trace_completeness == 1.0


def test_eval_permission_block_count_no_false_positives(tmp_path):
    """Non-blocked results should not be counted as permission blocks."""
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    _write_run(recorder, "task", [
        {"name": "bash", "arguments": {"command": "pytest"},
         "result": "All tests passed."},
    ], [], False, "done")

    result = evaluate(runs_path=str(runs_path),
                      memory_path=str(tmp_path / "nonexistent.json"),
                      skills_paths=[str(tmp_path / "empty")])

    assert result.permission_block_count == 0