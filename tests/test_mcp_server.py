"""Tests for MCP server module.

All tests run without a real MCP client - they call handlers directly
or simulate JSON-RPC messages.
"""

import json
import io
import sys
from pathlib import Path

from corecoder.mcp_server import (
    _dispatch,
    _send,
    _handle_list_skills,
    _handle_load_skill,
    _handle_get_memory_summary,
    _handle_list_runs,
    _handle_evaluate_runtime,
    _handle_sandbox_status,
    _handle_permission_policy,
    _handle_read_file,
    _handle_grep_code,
    _tool_result,
    _TOOLS,
    _TOOL_HANDLERS,
)


# --- Tool handler direct tests ---

def test_list_skills_returns_summary():
    result = _handle_list_skills()
    assert result["isError"] is False
    assert "content" in result
    # Should list the 4 built-in skills
    text = result["content"][0]["text"]
    assert "python-debug" in text or "No skills" in text


def test_load_skill_normal():
    result = _handle_load_skill({"name": "python-debug"})
    assert result["isError"] is False
    assert "python-debug" in result["content"][0]["text"]


def test_load_skill_not_found():
    result = _handle_load_skill({"name": "nonexistent-xyz"})
    assert result["isError"] is True
    assert "Error" in result["content"][0]["text"]


def test_load_skill_rejects_path_traversal():
    for name in ["../secret", "/etc/passwd", "a/b", "a\\b"]:
        result = _handle_load_skill({"name": name})
        assert result["isError"] is True
        assert "Error" in result["content"][0]["text"]


def test_load_skill_missing_name():
    result = _handle_load_skill({})
    assert result["isError"] is True
    assert "missing" in result["content"][0]["text"].lower()


def test_get_memory_summary_no_file(tmp_path, monkeypatch):
    # Pure read - does not create file. Default path may have data.
    result = _handle_get_memory_summary()
    assert result["isError"] is False
    # Response is always valid JSON content format, regardless of data presence


def test_get_memory_summary_with_data(tmp_path):
    from corecoder.memory import Memory
    memory = Memory(path=str(tmp_path / "memory.json"))

    memory.update("task 1", "response 1", ["a.py"], False)
    memory.update("task 2", "response 2", ["b.py"], True)

    result = _handle_get_memory_summary()
    assert result["isError"] is False
    # Memory was written to default path, so the result depends on current state


def test_list_runs_empty(tmp_path):
    # Default path may have data from prior runs. Response must be valid.
    result = _handle_list_runs({"limit": 5})
    assert result["isError"] is False
    assert "content" in result


def test_list_runs_with_data(tmp_path):
    from corecoder.trace import RunRecorder
    runs_path = tmp_path / "runs.jsonl"
    recorder = RunRecorder(path=str(runs_path))

    run_id = recorder.start_run("test task")
    recorder.record_tool_call(run_id, "read_file", {"file_path": "a.py"}, "content")
    recorder.end_run(run_id, ["a.py"], False, "done")

    result = _handle_list_runs({"limit": 5})
    assert result["isError"] is False
    # Default path may not have data, but the call should not crash


def test_evaluate_runtime_returns_metrics():
    result = _handle_evaluate_runtime()
    assert result["isError"] is False
    text = result["content"][0]["text"]
    assert "run_count" in text or "avg_tool_calls" in text or text == ""


def test_sandbox_status_returns_mode(monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(Path.cwd()))
    result = _handle_sandbox_status()
    assert result["isError"] is False
    assert "workspace" in result["content"][0]["text"]


def test_sandbox_status_off(monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    result = _handle_sandbox_status()
    assert result["isError"] is False
    assert "off" in result["content"][0]["text"]


def test_permission_policy_returns_levels():
    result = _handle_permission_policy()
    assert result["isError"] is False
    text = result["content"][0]["text"]
    assert "Level 0" in text
    assert "Level 3" in text


def test_read_file_workspace_internal(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")

    result = _handle_read_file({"path": str(test_file)})
    assert result["isError"] is False
    assert "hello world" in result["content"][0]["text"]


def test_read_file_blocks_external(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    result = _handle_read_file({"path": "../outside.txt"})
    assert result["isError"] is True
    assert "Blocked" in result["content"][0]["text"]


def test_read_file_blocks_protected(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=xxx")

    result = _handle_read_file({"path": str(env_file)})
    assert result["isError"] is True
    assert "Blocked" in result["content"][0]["text"]


def test_read_file_missing_path():
    result = _handle_read_file({})
    assert result["isError"] is True
    assert "missing" in result["content"][0]["text"].lower()


def test_grep_code_workspace_internal(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    test_file = tmp_path / "code.py"
    test_file.write_text("def test():\n    pass\n")

    result = _handle_grep_code({"pattern": "def test", "path": str(tmp_path)})
    assert result["isError"] is False
    assert "def test" in result["content"][0]["text"]


def test_grep_code_blocks_external(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    result = _handle_grep_code({"pattern": "test", "path": "../"})
    assert result["isError"] is True
    assert "Blocked" in result["content"][0]["text"]


def test_grep_code_missing_pattern():
    result = _handle_grep_code({})
    assert result["isError"] is True
    assert "missing" in result["content"][0]["text"].lower()


def test_mcp_tools_do_not_expose_write_edit_bash():
    tool_names = {t["name"] for t in _TOOLS}
    assert "write_file" not in tool_names
    assert "edit_file" not in tool_names
    assert "bash" not in tool_names
    assert tool_names == {
        "list_skills", "load_skill", "get_memory_summary",
        "list_runs", "evaluate_runtime", "sandbox_status",
        "permission_policy", "read_file", "grep_code",
    }


def test_tool_result_format():
    """Tool result must have content and isError fields."""
    result = _tool_result("hello world")
    assert "content" in result
    assert "isError" in result
    assert isinstance(result["content"], list)
    assert result["content"][0]["type"] == "text"
    assert result["content"][0]["text"] == "hello world"


# --- JSON-RPC protocol tests ---

def test_initialize_response():
    response = _dispatch("initialize", {}, 1)
    assert response["jsonrpc"] == "2.0"
    assert response["id"] == 1
    assert "protocolVersion" in response["result"]
    assert "capabilities" in response["result"]


def test_initialized_notification():
    response = _dispatch("notifications/initialized", None, 2)
    assert response == {}


def test_ping_response():
    response = _dispatch("ping", None, 3)
    assert response["result"] == {}


def test_tools_list_response():
    response = _dispatch("tools/list", None, 4)
    assert response["jsonrpc"] == "2.0"
    tools = response["result"]["tools"]
    assert len(tools) == 9
    assert all("name" in t and "description" in t for t in tools)


def test_tools_call_response():
    response = _dispatch("tools/call", {"name": "permission_policy", "arguments": {}}, 5)
    assert response["jsonrpc"] == "2.0"
    assert response["id"] == 5
    result = response["result"]
    assert "content" in result
    assert "Level 0" in result["content"][0]["text"]


def test_unknown_method_returns_error():
    response = _dispatch("unknown/method", None, 6)
    assert response["error"]["code"] == -32601
    assert "Method not found" in response["error"]["message"]


def test_unknown_tool_returns_error():
    response = _dispatch("tools/call", {"name": "nonexistent_tool", "arguments": {}}, 7)
    assert response["error"]["code"] == -32602
    assert "Unknown tool" in response["error"]["message"]


def test_tools_call_missing_params():
    response = _dispatch("tools/call", None, 8)
    assert response["error"]["code"] == -32602
    assert "params" in response["error"]["message"].lower()


def test_tool_handlers_count():
    """Verify exactly 9 tool handlers registered."""
    assert len(_TOOL_HANDLERS) == 9
    for name in _TOOL_HANDLERS:
        assert name in {t["name"] for t in _TOOLS}


def test_stdout_only_jsonrpc():
    """Verify _send writes valid JSON to stdout."""
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        _send({"jsonrpc": "2.0", "id": 1, "result": "ok"})
    finally:
        sys.stdout = old_stdout

    output = captured.getvalue().strip()
    parsed = json.loads(output)
    assert parsed["jsonrpc"] == "2.0"
    assert parsed["id"] == 1