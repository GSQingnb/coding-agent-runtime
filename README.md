# coding-agent-runtime

A lightweight Coding Agent Runtime with engineering extensions for real-world software development workflows.

[![Python](https://img.shields.io/badge/python-3.10+-blue)](https://python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://github.com/GSQingnb/coding-agent-runtime/actions/workflows/ci.yml/badge.svg)](https://github.com/GSQingnb/coding-agent-runtime/actions)

## Why This Project

A coding agent is more than an LLM with tool calling. For an agent to be useful in real development work, it needs:

- **Memory** — Remember what it worked on across long conversations and sessions.
- **Auditability** — Record every tool call, file change, and error so you can review what happened.
- **Safety** — Block dangerous commands, restrict file access to the project directory, and optionally isolate shell execution.
- **Reusability** — Capture task strategies (debugging, code review, refactoring) as reusable skills rather than relying on the model to improvise every time.
- **Measurability** — Track metrics and run standard task sets to verify agent behavior over time.
- **Interoperability** — Expose capabilities through a standard protocol so external AI clients can use them.

This project starts from a minimal agent loop (LLM + tools + context compression) and adds engineering infrastructure in focused, testable modules.

## Engineering Modules

| Problem | Solution | Module |
|---|---|---|
| Long tasks lose project state | Project Memory | `corecoder/memory.py` |
| Tool calls are hard to audit | Run Trace | `corecoder/trace.py` |
| Shell execution is risky | Permission System | `corecoder/permissions.py` |
| Tools may access files outside workspace | Workspace Sandbox | `corecoder/sandbox.py` |
| Local command execution lacks isolation | Docker Executor | `corecoder/executor.py` |
| Task strategies are not reusable | Skill System | `corecoder/skills.py` |
| Runtime behavior is hard to measure | Evaluation + Harness | `corecoder/eval.py`, `corecoder/harness.py` |
| External AI clients need standard tool access | MCP-compatible STDIO Server | `corecoder/mcp_server.py` |

## Architecture

```
corecoder/
├── agent.py          Agent loop + parallel tool execution
├── llm.py            Streaming LLM client with retry
├── cli.py            Interactive REPL with /commands
├── context.py        Context compression (3-layer)
├── config.py         Environment configuration
├── session.py        Session save and resume
├── prompt.py         System prompt generation
├── memory.py         Project-level long-term memory
├── trace.py          Run logging and traceability
├── permissions.py    Command risk classification
├── sandbox.py        Workspace boundary and protected paths
├── executor.py       Local and Docker execution backends
├── skills.py         Markdown skill discovery and loading
├── eval.py           Offline metrics from historical runs
├── harness.py        Agent evaluation harness with task sets
├── mcp_server.py     MCP-compatible STDIO server
└── tools/
    ├── bash.py       Shell execution with safety checks
    ├── edit.py       Search-and-replace file editing
    ├── read.py       File reading
    ├── write.py      File writing
    ├── glob_tool.py  File search by pattern
    ├── grep.py       Content search with regex
    ├── agent.py      Sub-agent spawning
    └── skill.py      Skill loading tool
```

## Install

```bash
git clone https://github.com/GSQingnb/coding-agent-runtime.git
cd coding-agent-runtime
python -m venv .venv
source .venv/bin/activate   # Linux / macOS
# or: .venv\Scripts\activate   # Windows
pip install -e ".[dev]"
```

Copy the example environment file and set your API key:

```bash
cp .env.example .env
# edit .env with your API key
```

## Usage

```bash
# Interactive REPL
corecoder

# Offline evaluation
python -m corecoder.eval

# Agent evaluation harness (dry-run: loads and validates task set)
python -m corecoder.harness benchmarks/tasks.jsonl

# MCP-compatible STDIO server
python -m corecoder.mcp_server
```

## Commands

```
/memory        Show project memory summary
/runs          Show recent run logs
/permissions   Show command permission policy
/sandbox       Show sandbox status
/skills        List available skills
/model         Show or switch model
/tokens        Token usage and cost estimate
/compact       Compress conversation context
/diff          Show files modified this session
/save          Save session to disk
/sessions      List saved sessions
/reset         Clear conversation history
/help          Show help
```

## Workspace Sandbox

A workspace-level boundary that limits built-in file tools (`read`, `write`, `edit`, `grep`, `glob`) to the project directory. Bash commands that attempt to leave the workspace (cd .., cd ~, access to /etc/ or C:\\Windows) are blocked. Protected files (.env, SSH keys, *.pem, *.key) cannot be accessed, except .env.example. This is a path-level boundary, not Docker/VM-level process isolation. Status: `/sandbox`.

## Docker Executor

An optional container-level execution backend for the `bash` tool. Default is `CORECODER_EXECUTOR=local` (subprocess in host environment). Set `CORECODER_EXECUTOR=docker` to run commands in a container with `--network=none`, workspace root mounted at `/workspace`, and no host environment variables injected. All existing safety checks (dangerous pattern detection, permission classification, sandbox validation) remain in effect. Docker mode cannot bypass the Permission System or Workspace Sandbox. Docker is not required; local mode works without it. This is a container-level execution backend, not a fully isolated security sandbox. The container shares the host kernel.

## Agent Evaluation Harness

Two complementary evaluation approaches:

- `python -m corecoder.eval` — Reads existing runtime artifacts (runs.jsonl, memory.json) and computes static metrics without invoking LLMs.
- `python -m corecoder.harness benchmarks/tasks.jsonl` — Loads and validates standard task sets. Default is dry-run only; actual execution requires an explicit runner callable. Tests use fake runners with no LLM dependency.

Metrics: run_count, avg_tool_calls, error_rate, permission_block_count, sandbox_block_count, trace_completeness, memory_update_count, skill_count.

## MCP Server

A minimal MCP-compatible STDIO server that exposes selected read-only and low-risk runtime capabilities as external agent tools via JSON-RPC over stdin/stdout. No external MCP SDK dependency; pure Python stdlib.

Exposed tools: `list_skills`, `load_skill`, `get_memory_summary`, `list_runs`, `evaluate_runtime`, `sandbox_status`, `permission_policy`, `read_file`, `grep_code`.

`write_file`, `edit_file`, and `bash` are intentionally not exposed in this version. File access goes through the workspace sandbox. Protected paths are blocked.

```bash
python -m corecoder.mcp_server
```

This is a minimal MCP-compatible server layer, not a complete MCP platform.

## Testing

```bash
python -m pytest -v
```

271 tests passed.

## License

MIT. This project adds engineering infrastructure to an MIT-licensed lightweight agent runtime. The added modules focus on project memory, run tracing, command permission control, workspace isolation, container execution, reusable skills, evaluation frameworks, and an MCP-compatible server layer.