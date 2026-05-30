# CoreCoder

A lightweight Coding Agent Runtime with engineering extensions for real-world development scenarios.

[![PyPI](https://img.shields.io/pypi/v/corecoder)](https://pypi.org/project/corecoder/)
[![Tests](https://github.com/GSQingnb/coding-agent-runtime/actions/workflows/ci.yml/badge.svg)](https://github.com/GSQingnb/coding-agent-runtime/actions)
[![Python](https://img.shields.io/badge/python-3.10+-blue)](https://python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[中文](README_CN.md) | [English](README.md)

CoreCoder includes an agent loop, tool calling, file I/O, bash execution, context compression, session persistence, and multi-model support. On top of this foundation, four engineering modules address common gaps between prototyping and production use of coding agents.

## Engineering Modules

| Problem | Solution | Module |
|---|---|---|
| Agent loses project state across long tasks and sessions | Persistent project memory with auto-recording | `corecoder/memory.py` |
| Tool execution lacks auditable records for review and failure attribution | Per-task run logging with tool call traces | `corecoder/trace.py` |
| Shell commands pose safety risks during autonomous execution | Risk-graded command classification and blocking | `corecoder/permissions.py` |
| Task strategies are not reusable across sessions | On-demand skill loading from Markdown files | `corecoder/skills.py` |

Each module has corresponding pytest tests and CLI commands (`/memory`, `/runs`, `/permissions`, `/skills`).

## Install

```bash
pip install corecoder
```

Copy the example environment file and set your API key:

```bash
cp .env.example .env
# edit .env with your API key
```

Any OpenAI-compatible API works:

```bash
# OpenAI
export OPENAI_API_KEY=sk-...
corecoder -m gpt-4o

# DeepSeek
export OPENAI_API_KEY=sk-... OPENAI_BASE_URL=https://api.deepseek.com
corecoder -m deepseek-chat

# Ollama (local)
export OPENAI_API_KEY=ollama OPENAI_BASE_URL=http://localhost:11434/v1
corecoder -m qwen2.5-coder

# One-shot mode
corecoder -p "add error handling to parse_config()"
```

## Commands

```
/model           Show current model
/model <name>    Switch model mid-conversation
/compact         Compress conversation context
/tokens          Token usage and cost estimate
/diff            Show files modified this session
/save            Save session to disk
/sessions        List saved sessions
/reset           Clear conversation history
/memory          Show project memory summary
/runs            Show recent run logs
/permissions     Show command permission policy
/skills          List available skills
quit             Exit
```

## Architecture

```
corecoder/
├── agent.py          Agent loop + parallel tool execution
├── cli.py            Interactive REPL with /commands
├── llm.py            Streaming client with retry
├── context.py        Context compression
├── config.py         Environment configuration
├── session.py        Session save and resume
├── prompt.py         System prompt
├── memory.py         Project-level long-term memory
├── trace.py          Run logging and traceability
├── permissions.py    Command risk classification
├── skills.py         Skill discovery and loading
├── eval.py           Evaluation metrics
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

## Workspace Sandbox

CoreCoder includes a workspace-level sandbox that limits built-in tools to the project directory. This is a minimum workspace boundary, not a Docker/VM-level security sandbox.

- File tools (read, write, edit, grep, glob) can only access paths within workspace root.
- Bash commands that attempt to leave the workspace (cd .., cd ~, access to /etc/ or C:\\Windows) are blocked.
- Protected files (.env, SSH keys, *.pem, *.key) cannot be read or written, except `.env.example`.
- Set `CORECODER_SANDBOX=off` to disable; set `CORECODER_WORKSPACE_ROOT` to change the root.
- Status: `/sandbox`

## Use as a Library

```python
from corecoder import Agent, LLM

llm = LLM(model="gpt-4o", api_key="your-key")
agent = Agent(llm=llm)
response = agent.chat("find all TODO comments in this project")
```

## Add Custom Tools

```python
from corecoder.tools.base import Tool

class HttpTool(Tool):
    name = "http"
    description = "Fetch a URL."
    parameters = {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    }

    def execute(self, url: str) -> str:
        import urllib.request
        return urllib.request.urlopen(url).read().decode()[:5000]
```

## Run Tests

```bash
pip install -e ".[dev]"
pytest
```

## Evaluation

Compute engineering metrics from existing run data without invoking LLMs:

```bash
python -m corecoder.eval
```

Output:

```
run_count: 12
avg_tool_calls: 3.25
error_rate: 16.67%
permission_block_count: 2
trace_completeness: 100.00%
memory_update_count: 12
skill_count: 4
```

Metrics include: task count, average tool calls per task, error rate, permission block count, trace field completeness, memory update count, and available skill count.

## License

MIT. This project builds engineering extensions on top of an MIT-licensed lightweight coding-agent runtime. The added modules focus on project memory, run tracing, command permission control, reusable skills, and evaluation.