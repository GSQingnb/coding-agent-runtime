"""Minimal MCP-compatible STDIO server.

Exposes selected read-only and low-risk runtime capabilities as
MCP tools via JSON-RPC over stdin/stdout. All debug and error
output goes to stderr to keep the protocol channel clean.

First version intentionally does NOT expose write, edit, or bash.
File access still goes through the workspace sandbox.
"""

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any


# --- Protocol helpers ---

def _log(msg: str):
    """Write debug/error messages to stderr."""
    print(f"[mcp_server] {msg}", file=sys.stderr, flush=True)


def _send(response: dict):
    """Send a JSON-RPC response to stdout."""
    sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error_response(request_id: Any, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def _success_response(request_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _tool_result(text: str, is_error: bool = False) -> dict:
    """Format a tool result in MCP content format."""
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


# --- Tool handlers ---

def _handle_list_skills() -> dict:
    from .skills import discover_skills
    skills = discover_skills()
    lines = []
    for s in skills:
        if s.description:
            lines.append(f"- {s.name}: {s.description}")
        else:
            lines.append(f"- {s.name}")
    return _tool_result("\n".join(lines) if lines else "No skills found.")


def _handle_load_skill(args: dict) -> dict:
    from .skills import load_skill
    name = args.get("name", "")
    if not name:
        return _tool_result("Error: missing required parameter 'name'", is_error=True)
    result = load_skill(name)
    is_error = result.startswith("Error:")
    return _tool_result(result, is_error=is_error)


def _handle_get_memory_summary() -> dict:
    """Pure read - does not create memory file."""
    memory_path = Path(".corecoder/memory/memory.json")
    if not memory_path.exists():
        return _tool_result("No memory entries found.")

    try:
        with open(memory_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, KeyError):
        return _tool_result("Error: memory file is invalid", is_error=True)

    tasks = data.get("task_history", [])
    if not tasks:
        return _tool_result("No memory entries found.")

    lines = [f"Memory entries: {len(tasks)}"]
    for task in tasks[-5:]:
        ts = task.get("timestamp", "")
        user_task = task.get("user_task", "")
        files = task.get("changed_files", [])
        error = "yes" if task.get("error_detected") else "no"
        lines.append(f"[{ts}] {user_task}")
        lines.append(f"  Files: {', '.join(files) if files else 'none'}")
        lines.append(f"  Error: {error}")
    return _tool_result("\n".join(lines))


def _handle_list_runs(args: dict) -> dict:
    """Pure read - does not create runs file."""
    runs_path = Path(".corecoder/runs/runs.jsonl")
    if not runs_path.exists():
        return _tool_result("No runs recorded.")

    limit = min(int(args.get("limit", 10)), 50)
    runs = []
    with open(runs_path, "r", encoding="utf-8") as f:
        for line in f:
            try:
                runs.append(json.loads(line.strip()))
            except json.JSONDecodeError:
                continue

    if not runs:
        return _tool_result("No runs recorded.")

    recent = runs[-limit:][::-1]
    lines = [f"Recent runs: {len(recent)}"]
    for run in recent:
        tools = [tc["name"] for tc in run.get("tool_calls", [])]
        files = run.get("changed_files", [])
        error = "yes" if run.get("error_detected") else "no"
        ts = run.get("timestamp", "")
        lines.append(f"[{ts}] {run.get('user_task', '')}")
        lines.append(f"  Tools: {', '.join(tools) if tools else 'none'}")
        lines.append(f"  Files: {', '.join(files) if files else 'none'}")
        lines.append(f"  Error: {error}")
    return _tool_result("\n".join(lines))


def _handle_evaluate_runtime() -> dict:
    from .eval import evaluate
    result = evaluate()
    return _tool_result("\n".join(result.details.get("lines", [])))


def _handle_sandbox_status() -> dict:
    from .sandbox import sandbox_enabled, workspace_root

    if sandbox_enabled():
        text = (
            f"Sandbox:\n"
            f"- Mode: workspace\n"
            f"- Workspace root: {workspace_root()}\n"
            f"- Protected files: .env, .env.*, id_rsa, id_ed25519, *.pem, *.key"
        )
    else:
        text = "Sandbox:\n- Mode: off"
    return _tool_result(text)


def _handle_permission_policy() -> dict:
    text = (
        "Permission Policy:\n"
        "- Level 0 (read-only): allowed\n"
        "- Level 1 (low-risk): allowed\n"
        "- Level 2 (medium-risk): blocked, requires confirmation\n"
        "- Level 3 (high-risk): blocked"
    )
    return _tool_result(text)


def _handle_read_file(args: dict) -> dict:
    from .sandbox import SandboxError, ensure_workspace_path

    path = args.get("path", "")
    if not path:
        return _tool_result("Error: missing required parameter 'path'", is_error=True)

    try:
        p = ensure_workspace_path(path)
        if not p.exists():
            return _tool_result(f"Error: file not found: {path}", is_error=True)
        if not p.is_file():
            return _tool_result(f"Error: not a file: {path}", is_error=True)
        content = p.read_text(errors="replace")
        return _tool_result(content)
    except SandboxError as e:
        return _tool_result(f"Blocked: {e}", is_error=True)


def _handle_grep_code(args: dict) -> dict:
    import re
    from .sandbox import SandboxError, ensure_workspace_path

    pattern = args.get("pattern", "")
    path = args.get("path", ".")
    max_results = min(int(args.get("max_results", 50)), 200)

    if not pattern:
        return _tool_result("Error: missing required parameter 'pattern'", is_error=True)

    try:
        regex = re.compile(pattern)
    except re.error as e:
        return _tool_result(f"Invalid regex: {e}", is_error=True)

    try:
        base = ensure_workspace_path(path)
    except SandboxError as e:
        return _tool_result(f"Blocked: {e}", is_error=True)

    _SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", "dist", "build"}
    matches = []

    if base.is_file():
        files = [base]
    else:
        files = []
        for item in base.rglob("*"):
            if any(part in _SKIP_DIRS for part in item.parts):
                continue
            if item.is_file():
                files.append(item)
                if len(files) >= 5000:
                    break

    for fp in files:
        try:
            text = fp.read_text(errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if regex.search(line):
                matches.append(f"{fp}:{lineno}: {line.rstrip()}")
                if len(matches) >= max_results:
                    matches.append(f"... ({max_results} match limit reached)")
                    return _tool_result("\n".join(matches))

    return _tool_result("\n".join(matches) if matches else "No matches found.")


# --- Tool registry ---

_TOOLS = [
    {"name": "list_skills", "description": "List available skills with name and description."},
    {"name": "load_skill", "description": "Load a skill by name. Returns the skill instructions.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "get_memory_summary", "description": "Return the project memory summary."},
    {"name": "list_runs", "description": "List recent run trace entries.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}},
    {"name": "evaluate_runtime", "description": "Compute evaluation metrics from existing runtime data."},
    {"name": "sandbox_status", "description": "Return current sandbox mode, workspace root, and protected paths."},
    {"name": "permission_policy", "description": "Return the command permission policy summary."},
    {"name": "read_file", "description": "Read a file within the workspace. Protected files are blocked.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "grep_code", "description": "Search file contents with regex within the workspace.",
     "inputSchema": {"type": "object", "properties": {
         "pattern": {"type": "string"},
         "path": {"type": "string", "default": "."},
         "max_results": {"type": "integer", "default": 50},
     }, "required": ["pattern"]}},
]

_TOOL_HANDLERS = {
    "list_skills": lambda args: _handle_list_skills(),
    "load_skill": lambda args: _handle_load_skill(args),
    "get_memory_summary": lambda args: _handle_get_memory_summary(),
    "list_runs": lambda args: _handle_list_runs(args),
    "evaluate_runtime": lambda args: _handle_evaluate_runtime(),
    "sandbox_status": lambda args: _handle_sandbox_status(),
    "permission_policy": lambda args: _handle_permission_policy(),
    "read_file": lambda args: _handle_read_file(args),
    "grep_code": lambda args: _handle_grep_code(args),
}


# --- JSON-RPC dispatcher ---

def _dispatch(method: str, params: dict | None, request_id: Any) -> dict:
    if method == "initialize":
        return _success_response(request_id, {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "corecoder-mcp", "version": "1.0.0"},
        })
    elif method == "notifications/initialized":
        return {}
    elif method == "ping":
        return _success_response(request_id, {})
    elif method == "tools/list":
        return _success_response(request_id, {"tools": _TOOLS})
    elif method == "tools/call":
        if not params:
            return _error_response(request_id, -32602, "Invalid params: missing params")
        tool_name = params.get("name", "")
        tool_args = params.get("arguments", {})
        handler = _TOOL_HANDLERS.get(tool_name)
        if handler is None:
            return _error_response(request_id, -32602, f"Unknown tool: {tool_name}")
        try:
            result = handler(tool_args)
            return _success_response(request_id, result)
        except Exception:
            _log(traceback.format_exc())
            return _error_response(request_id, -32603, "Tool execution error")
    else:
        return _error_response(request_id, -32601, f"Method not found: {method}")


def serve():
    """Run the MCP STDIO server loop."""
    _log("MCP server starting on STDIO")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            _send(_error_response(None, -32700, f"Parse error: {e}"))
            continue

        request_id = msg.get("id")
        method = msg.get("method", "")

        if not method:
            _send(_error_response(request_id, -32600, "Invalid Request: missing method"))
            continue

        response = _dispatch(method, msg.get("params"), request_id)
        if response:
            _send(response)


def main():
    """CLI entry point."""
    if len(sys.argv) > 1 and sys.argv[1] in ("--help", "-h"):
        print("Usage: python -m corecoder.mcp_server")
        print()
        print("Minimal MCP-compatible STDIO server for CoreCoder.")
        print("Exposes 9 read-only / low-risk runtime capabilities as MCP tools.")
        print()
        print("Transport: STDIO (JSON-RPC over stdin/stdout)")
        print("Connect from any MCP-compatible client via stdio transport.")
        return
    serve()


if __name__ == "__main__":
    main()