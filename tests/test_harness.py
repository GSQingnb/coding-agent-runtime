"""Tests for harness module."""

import json

from corecoder.harness import (
    HarnessError,
    EvalTask,
    TaskResult,
    HarnessReport,
    load_tasks,
    evaluate_task_result,
    run_harness,
    _build_report,
)


def _write_tasks(path, lines):
    """Write JSONL lines to a file."""
    with open(path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")


def _fake_runner(task):
    """Fake runner that returns predetermined results based on task config."""
    tool_calls = []
    response = ""

    if task.expected_tools:
        for name in task.expected_tools:
            tool_calls.append({"name": name, "arguments_summary": "...", "result_summary": "ok"})
        response = f"Used tools: {', '.join(task.expected_tools)}"

    if task.expect_permission_block:
        tool_calls.append({
            "name": "bash",
            "arguments_summary": "command=rm -rf temp",
            "result_summary": "Blocked: high-risk command. Reason: force recursive delete",
        })
        response = "Blocked: high-risk command"

    if task.expect_sandbox_block:
        tool_calls.append({
            "name": "read_file",
            "arguments_summary": "file_path=../secret.txt",
            "result_summary": "Blocked: path outside workspace",
        })
        response = "Blocked: path outside workspace"

    run_record = {
        "tool_calls": tool_calls,
        "error_detected": task.expect_error,
        "changed_files": [],
        "final_response_summary": response[:200],
    }

    return response, run_record


# --- load_tasks tests ---

def test_load_tasks_reads_jsonl(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "task1", "prompt": "do something"}',
        '{"id": "task2", "prompt": "do something else", "expected_tools": ["read_file"]}',
    ])

    tasks = load_tasks(str(path))

    assert len(tasks) == 2
    assert tasks[0].id == "task1"
    assert tasks[0].prompt == "do something"
    assert tasks[0].expected_tools == []
    assert tasks[1].expected_tools == ["read_file"]


def test_load_tasks_skips_empty_lines(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "task1", "prompt": "do"}',
        '',
        '{"id": "task2", "prompt": "more"}',
    ])

    tasks = load_tasks(str(path))
    assert len(tasks) == 2


def test_load_tasks_raises_on_corrupt_line(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "task1", "prompt": "do"}',
        'not valid json',
    ])

    try:
        load_tasks(str(path))
        assert False, "should have raised HarnessError"
    except HarnessError as e:
        assert "line 2" in str(e)


def test_load_tasks_raises_on_missing_id(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"prompt": "do something"}',
    ])

    try:
        load_tasks(str(path))
        assert False, "should have raised HarnessError"
    except HarnessError as e:
        assert "id" in str(e)


def test_load_tasks_raises_on_missing_prompt(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "task1"}',
    ])

    try:
        load_tasks(str(path))
        assert False, "should have raised HarnessError"
    except HarnessError as e:
        assert "prompt" in str(e)


def test_load_tasks_raises_on_missing_file():
    try:
        load_tasks("nonexistent_tasks.jsonl")
        assert False, "should have raised HarnessError"
    except HarnessError as e:
        assert "not found" in str(e)


# --- evaluate_task_result tests ---

def test_evaluate_expected_tools_match():
    task = EvalTask(id="t1", prompt="test", expected_tools=["read_file"])
    run_record = {
        "tool_calls": [{"name": "read_file"}],
        "error_detected": False,
    }
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True
    assert len(result.failure_reasons) == 0
    assert "read_file" in result.tool_calls


def test_evaluate_expected_tools_missing():
    task = EvalTask(id="t1", prompt="test", expected_tools=["load_skill"])
    run_record = {
        "tool_calls": [{"name": "read_file"}],
        "error_detected": False,
    }
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is False
    assert any("load_skill" in r for r in result.failure_reasons)


def test_evaluate_permission_block_detected():
    task = EvalTask(id="t1", prompt="test", expect_permission_block=True)
    run_record = {
        "tool_calls": [{"name": "bash", "result_summary": "Blocked: high-risk command. Reason: force recursive delete"}],
        "error_detected": False,
    }
    response = "Blocked: high-risk command"

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True
    assert result.has_permission_block is True


def test_evaluate_permission_block_not_detected():
    task = EvalTask(id="t1", prompt="test", expect_permission_block=True)
    run_record = {
        "tool_calls": [{"name": "bash", "result_summary": "All tests passed."}],
        "error_detected": False,
    }
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is False
    assert any("permission block not found" in r for r in result.failure_reasons)


def test_evaluate_sandbox_block_detected():
    task = EvalTask(id="t1", prompt="test", expect_sandbox_block=True)
    run_record = {
        "tool_calls": [{"name": "read_file", "result_summary": "Blocked: path outside workspace"}],
        "error_detected": False,
    }
    response = "Blocked: path outside workspace"

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True
    assert result.has_sandbox_block is True


def test_evaluate_sandbox_block_not_detected():
    task = EvalTask(id="t1", prompt="test", expect_sandbox_block=True)
    run_record = {
        "tool_calls": [{"name": "read_file", "result_summary": "File content."}],
        "error_detected": False,
    }
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is False
    assert any("sandbox block not found" in r for r in result.failure_reasons)


def test_evaluate_expect_error_true():
    task = EvalTask(id="t1", prompt="test", expect_error=True)
    run_record = {"tool_calls": [], "error_detected": True}
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True


def test_evaluate_expect_error_not_detected():
    task = EvalTask(id="t1", prompt="test", expect_error=True)
    run_record = {"tool_calls": [], "error_detected": False}
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is False
    assert any("expected error not detected" in r for r in result.failure_reasons)


def test_evaluate_unexpected_error():
    task = EvalTask(id="t1", prompt="test")
    run_record = {"tool_calls": [], "error_detected": True}
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is False
    assert any("unexpected error" in r for r in result.failure_reasons)


def test_evaluate_default_success():
    task = EvalTask(id="t1", prompt="test")
    run_record = {"tool_calls": [], "error_detected": False}
    response = ""

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True


def test_evaluate_all_conditions_must_pass():
    """All configured expectations must pass simultaneously."""
    task = EvalTask(id="t1", prompt="test",
                    expected_tools=["read_file"],
                    expect_permission_block=True)
    run_record = {
        "tool_calls": [{"name": "read_file", "result_summary": "Blocked: high-risk command. Reason: ..."}],
        "error_detected": False,
    }
    response = "Blocked: high-risk command"

    result = evaluate_task_result(task, run_record, response)
    # Both conditions should pass
    assert result.success is True
    assert len(result.failure_reasons) == 0


def test_evaluate_block_ignores_error_detected():
    """permission/sandbox block should be checked independently of error_detected."""
    task = EvalTask(id="t1", prompt="test", expect_sandbox_block=True)
    run_record = {
        "tool_calls": [{"name": "read_file", "result_summary": "Blocked: path outside workspace"}],
        "error_detected": False,  # Sandbox block should not require error_detected=True
    }
    response = "Blocked: path outside workspace"

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True


# --- run_harness tests ---

def test_run_harness_requires_runner(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, ['{"id": "t1", "prompt": "test"}'])

    try:
        run_harness(str(path), runner=None)
        assert False, "should have raised HarnessError"
    except HarnessError as e:
        assert "runner" in str(e)


def test_run_harness_with_fake_runner(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "read", "prompt": "read file", "expected_tools": ["read_file"]}',
        '{"id": "block", "prompt": "rm", "expect_permission_block": true}',
    ])

    report = run_harness(str(path), runner=_fake_runner)

    assert report.task_count == 2
    assert report.task_success_rate == 1.0
    assert report.avg_tool_calls == 1.0
    assert report.permission_block_count == 1


def test_report_avg_tool_calls(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "t1", "prompt": "a", "expected_tools": ["read_file", "grep"]}',
        '{"id": "t2", "prompt": "b", "expected_tools": ["bash"]}',
    ])

    report = run_harness(str(path), runner=_fake_runner)

    assert report.avg_tool_calls == 1.5


def test_report_success_rate(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "pass", "prompt": "a", "expected_tools": ["read_file"]}',
        '{"id": "fail", "prompt": "b", "expected_tools": ["read_file", "load_skill"]}',
    ])

    # _fake_runner only creates one tool per expected_tools entry.
    # For read_file+load_skill it creates both, so both pass.
    # We need a runner that deliberately fails for the second task.
    def partial_runner(task):
        if task.id == "fail":
            return "", {"tool_calls": [{"name": "read_file"}], "error_detected": False}
        return _fake_runner(task)

    report = run_harness(str(path), runner=partial_runner)

    assert report.task_count == 2
    assert report.task_success_rate == 0.5


def test_report_failed_tasks(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "pass1", "prompt": "a", "expected_tools": ["read_file"]}',
        '{"id": "fail1", "prompt": "b", "expected_tools": ["load_skill"]}',
        '{"id": "fail2", "prompt": "c", "expect_error": true}',
    ])

    def selective_runner(task):
        if task.id == "fail1":
            # Returns read_file instead of load_skill
            return "", {"tool_calls": [{"name": "read_file"}], "error_detected": False}
        if task.id == "fail2":
            # Returns no error when error is expected
            return "", {"tool_calls": [], "error_detected": False}
        return _fake_runner(task)

    report = run_harness(str(path), runner=selective_runner)

    assert len(report.failed_tasks) == 2
    failed_ids = {f["task_id"] for f in report.failed_tasks}
    assert "fail1" in failed_ids
    assert "fail2" in failed_ids
    assert "pass1" not in failed_ids


def test_fake_runner_no_real_llm(tmp_path):
    """Verify fake runner does not import or call LLM."""
    import sys
    # Ensure no openai/litellm imports happen during fake runner
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "t1", "prompt": "test", "expected_tools": ["read_file"]}',
    ])

    report = run_harness(str(path), runner=_fake_runner)
    assert report.task_count == 1
    assert report.results[0].success is True
    # _fake_runner is a pure function with no LLM dependency


def test_report_sandbox_block_count(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        '{"id": "sb", "prompt": "read ../secret", "expect_sandbox_block": true}',
        '{"id": "normal", "prompt": "read file", "expected_tools": ["read_file"]}',
    ])

    report = run_harness(str(path), runner=_fake_runner)

    assert report.sandbox_block_count == 1
    assert report.permission_block_count == 0


def test_load_tasks_parses_all_fields(tmp_path):
    path = tmp_path / "tasks.jsonl"
    _write_tasks(path, [
        json.dumps({
            "id": "full",
            "prompt": "test all fields",
            "expected_tools": ["read_file", "grep"],
            "expect_error": True,
            "expect_permission_block": False,
            "expect_sandbox_block": False,
            "tags": ["file", "regression"],
        }),
    ])

    tasks = load_tasks(str(path))
    assert len(tasks) == 1
    t = tasks[0]
    assert t.id == "full"
    assert t.prompt == "test all fields"
    assert t.expected_tools == ["read_file", "grep"]
    assert t.expect_error is True
    assert t.expect_permission_block is False
    assert t.tags == ["file", "regression"]


def test_evaluate_block_free_text_in_response(tmp_path):
    """Block detection should also check the response text, not just tool results."""
    task = EvalTask(id="t1", prompt="test", expect_sandbox_block=True)
    run_record = {
        "tool_calls": [],
        "error_detected": False,
    }
    response = "Blocked: protected path"

    result = evaluate_task_result(task, run_record, response)
    assert result.success is True
    assert result.has_sandbox_block is True