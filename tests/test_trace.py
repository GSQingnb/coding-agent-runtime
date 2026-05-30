"""Tests for trace module."""

import json
import time
from pathlib import Path

from corecoder.trace import RunRecorder


def test_trace_init_creates_file(tmp_path):
    """Initialize should create directory and file."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    assert trace_path.exists()
    assert trace_path.parent.is_dir()


def test_trace_start_run_creates_active_run(tmp_path):
    """start_run should create active run in memory."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    run_id = recorder.start_run("test task")

    assert run_id in recorder.active_runs
    assert recorder.active_runs[run_id]["user_task"] == "test task"
    assert len(recorder.active_runs[run_id]["tool_calls"]) == 0


def test_trace_record_tool_call_updates_active_run(tmp_path):
    """record_tool_call should update active run."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    run_id = recorder.start_run("test task")
    recorder.record_tool_call(run_id, "read_file", {"file_path": "test.py"}, "content")

    assert len(recorder.active_runs[run_id]["tool_calls"]) == 1
    assert recorder.active_runs[run_id]["tool_calls"][0]["name"] == "read_file"


def test_trace_end_run_appends_to_file(tmp_path):
    """end_run should append JSON line to file."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    run_id = recorder.start_run("test task")
    time.sleep(0.1)  # Ensure duration > 0
    recorder.end_run(run_id, ["test.py"], False, "Done")

    assert trace_path.exists()
    with open(trace_path, "r") as f:
        content = f.read()

    assert "test task" in content
    assert "test.py" in content
    assert "Done" in content
    assert run_id not in recorder.active_runs


def test_trace_list_returns_recent_runs(tmp_path):
    """list_runs should return recent runs in reverse order."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    for i in range(3):
        run_id = recorder.start_run(f"task {i}")
        recorder.end_run(run_id, [], False, f"done {i}")

    runs = recorder.list_runs(limit=2)

    assert len(runs) == 2
    assert "task 2" in runs[0]["user_task"]
    assert "task 1" in runs[1]["user_task"]


def test_trace_tool_output_is_truncated(tmp_path):
    """Tool output should be truncated in summary."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    run_id = recorder.start_run("test task")
    long_result = "x" * 300
    recorder.record_tool_call(run_id, "bash", {"command": "echo test"}, long_result)

    tool_call = recorder.active_runs[run_id]["tool_calls"][0]
    assert len(tool_call["result_summary"]) <= 203  # 200 + "..."


def test_trace_sanitizes_api_keys(tmp_path):
    """Should filter sk- API keys."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    text = "API_KEY=sk-abc1234567890defghijklmnop"
    sanitized = recorder._sanitize(text)

    assert "API_KEY=***" in sanitized
    assert "sk-abc123" not in sanitized


def test_trace_empty_file_returns_empty_list(tmp_path):
    """Empty file should return empty list."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    runs = recorder.list_runs()

    assert runs == []


def test_trace_calculates_duration(tmp_path):
    """Should calculate duration correctly."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    run_id = recorder.start_run("test task")
    time.sleep(0.2)
    recorder.end_run(run_id, [], False, "done")

    runs = recorder.list_runs()
    assert runs[0]["duration_seconds"] >= 0.2


def test_trace_preserves_original_key_case(tmp_path):
    """Should preserve original key case."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    text = "API_KEY=sk-xyz DB_PASS=secret"
    sanitized = recorder._sanitize(text)

    assert "API_KEY=***" in sanitized
    assert "DB_PASS=***" in sanitized
    assert "sk-xyz" not in sanitized
    assert "secret" not in sanitized


def test_trace_multiple_runs_list_correct(tmp_path):
    """Multiple runs should be stored and listed correctly."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    for i in range(5):
        run_id = recorder.start_run(f"task {i}")
        recorder.end_run(run_id, [f"file{i}.py"], i % 2 == 0, f"response {i}")

    runs = recorder.list_runs(limit=3)

    assert len(runs) == 3
    assert runs[0]["user_task"] == "task 4"
    assert runs[2]["user_task"] == "task 2"
    assert all("duration_seconds" in r for r in runs)


def test_trace_detect_error_case_insensitive(tmp_path):
    """Error detection should be case-insensitive for explicit signals."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    assert recorder.detect_error("Error: failed") is True
    assert recorder.detect_error("ERROR: something") is True
    assert recorder.detect_error("exception: ValueError") is True
    assert recorder.detect_error("EXCEPTION: test") is True
    assert recorder.detect_error("Traceback (most recent call last):\n  File ...") is True
    assert recorder.detect_error("TRACEBACK (MOST RECENT CALL LAST): line 1") is True
    assert recorder.detect_error("command timed out after 30s") is True
    assert recorder.detect_error("Command Timed Out After 60s") is True
    assert recorder.detect_error("[exit code: 1]") is True
    assert recorder.detect_error("[Exit Code: 2]") is True
    assert recorder.detect_error("Sub-agent error: timeout") is True
    assert recorder.detect_error("Success") is False
    assert recorder.detect_error("") is False


def test_trace_sanitize_does_not_hide_file_path(tmp_path):
    """Should not hide file_path parameter."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    text = "file_path=main.py timeout=120 command=ls"
    sanitized = recorder._sanitize(text)

    assert "file_path=main.py" in sanitized
    assert "timeout=120" in sanitized
    assert "command=ls" in sanitized


def test_trace_sanitize_filters_sensitive_keys(tmp_path):
    """Should filter sensitive key values."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    text = "api_key=sk-xyz token=abc password=123 auth=secret"
    sanitized = recorder._sanitize(text)

    assert "api_key=***" in sanitized
    assert "token=***" in sanitized
    assert "password=***" in sanitized
    assert "auth=***" in sanitized
    assert "sk-xyz" not in sanitized
    assert "abc" not in sanitized
    assert "123" not in sanitized
    assert "secret" not in sanitized


def test_trace_sanitize_then_truncate_order(tmp_path):
    """Sanitize should happen before truncate."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    # Long text with sensitive info (space ensures \b word boundary before key)
    long_text = "x" * 100 + " api_key=sk-xyz" + "y" * 200
    truncated = recorder._truncate(recorder._sanitize(long_text), 150)

    assert len(truncated) <= 153  # 150 + "..."
    # api_key should be sanitized before truncation
    if "api_key" in truncated:
        assert "api_key=***" in truncated


def test_trace_end_run_nonexistent_id(tmp_path):
    """end_run with nonexistent run_id should be safe."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    # Should not raise exception
    recorder.end_run("nonexistent_id", [], False, "test")

    runs = recorder.list_runs()
    assert len(runs) == 0


def test_detect_error_ignores_skill_instruction_text(tmp_path):
    """Skill instructions mentioning errors/exceptions/traceback should not be flagged."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    skill_text = (
        "Use this skill when the task involves Python exceptions, "
        "failing tests, import errors, or runtime errors."
    )
    assert recorder.detect_error(skill_text) is False
    assert recorder.detect_error("Read the traceback carefully to find the bug.") is False
    assert recorder.detect_error("The test failed due to a missing import.") is False


def test_detect_error_finds_real_failures(tmp_path):
    """Real error signals should still be detected."""
    trace_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(trace_path))

    assert recorder.detect_error("Error: failed to parse config") is True
    assert recorder.detect_error("Error: skill not found: xyz") is True
    assert recorder.detect_error("Traceback (most recent call last):\n  File \"a.py\"") is True
    assert recorder.detect_error("command timed out after 120s") is True
    assert recorder.detect_error("process [exit code: 1]") is True
    assert recorder.detect_error("Sub-agent error: connection refused") is True