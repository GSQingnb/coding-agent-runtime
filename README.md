# coding-agent-runtime

A lightweight Coding Agent Runtime with engineering extensions for real-world software development workflows.

[![Python](https://img.shields.io/badge/python-3.10+-blue)](https://python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

This repository provides a compact coding-agent runtime exposed through the `corecoder` CLI and Python package. It includes an agent loop, tool calling, file I/O, bash execution, context compression, session persistence, and multi-model support.

On top of this foundation, a set of engineering modules address common gaps between prototype coding agents and real-world development workflows: project memory, run tracing, command permission control, workspace-level sandboxing, reusable skills, and offline evaluation.

## Why this project

A minimal coding agent can call tools and edit files, but real development tasks require more than tool access.

Long-running tasks need project memory. Tool calls need audit trails. Shell commands need safety boundaries. Repeated task types need reusable execution strategies. Runtime behavior also needs measurable indicators instead of relying only on subjective impressions.

This project focuses on these engineering concerns around a lightweight coding-agent runtime.

## Engineering Modules

| Problem                                                                   | Solution                                                  | Module                     |
| ------------------------------------------------------------------------- | --------------------------------------------------------- | -------------------------- |
| Agent loses project state across long tasks and sessions                  | Persistent project memory with engineering-task filtering | `corecoder/memory.py`      |
| Tool execution lacks auditable records for review and failure attribution | Per-task run logging with tool call traces                | `corecoder/trace.py`       |
| Shell commands pose safety risks during autonomous execution              | Risk-graded command classification and blocking           | `corecoder/permissions.py` |
| Built-in tools may access files outside the project                       | Workspace-level path boundary and protected file checks   | `corecoder/sandbox.py`     |
| Task strategies are not reusable across sessions                          | On-demand skill loading from Markdown files               | `corecoder/skills.py`      |
| Runtime behavior is hard to quantify                                      | Lightweight metrics over run logs, memory, and skills     | `corecoder/eval.py`        |

These modules are covered by pytest tests and exposed through CLI commands where appropriate (`/memory`, `/runs`, `/permissions`, `/sandbox`, `/skills`) or through the offline evaluation entry point (`python -m corecoder.eval`).

## Install

Clone the repository and install it in editable mode:

```bash
git clone https://github.com/GSQingnb/coding-agent-runtime.git
cd coding-agent-runtime
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

macOS / Linux:

```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

Copy the example environment file and set your API key:

```bash
cp .env.example .env
# edit .env with your API key
```

Windows PowerShell:

```powershell
copy .env.example .env
notepad .env
```

Example `.env` configuration:

```bash
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://api.deepseek.com
CORECODER_MODEL=deepseek-chat
```

Any OpenAI-compatible API can be used:

```bash
# OpenAI
OPENAI_API_KEY=sk-...
CORECODER_MODEL=gpt-4o

# DeepSeek
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.deepseek.com
CORECODER_MODEL=deepseek-chat

# Ollama local runtime
OPENAI_API_KEY=ollama
OPENAI_BASE_URL=http://localhost:11434/v1
CORECODER_MODEL=qwen2.5-coder
```

Run the CLI:

```bash
corecoder
```

One-shot mode:

```bash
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
/sandbox         Show workspace sandbox status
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
├── sandbox.py        Workspace boundary and protected path checks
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

The runtime includes a workspace-level sandbox that limits built-in tools to the current project directory. This is a minimum workspace boundary, not a Docker/VM-level security sandbox.

* File tools (`read`, `write`, `edit`, `grep`, `glob`) can only access paths within the workspace root.
* Bash commands that attempt to leave the workspace, such as `cd ..`, `cd ~`, access to `/etc/`, or access to `C:\Windows`, are blocked.
* Protected files such as `.env`, SSH keys, `*.pem`, and `*.key` cannot be read or written, except `.env.example`.
* Set `CORECODER_SANDBOX=off` to disable the workspace sandbox.
* Set `CORECODER_WORKSPACE_ROOT` to change the workspace root.
* Use `/sandbox` to inspect the current sandbox status.

## Project Memory and Run Trace

The runtime separates long-term project memory from execution trace logs.

* Run Trace records all user tasks for auditability.
* Project Memory records engineering-relevant tasks only to reduce long-term memory pollution.
* Memory summaries are injected into the agent context in compact form.
* Trace logs are used for review, debugging, and offline evaluation.

This separation keeps the execution history complete while keeping the reasoning context concise.

## Skill System

Skills are reusable task instructions stored as Markdown files. The system prompt only includes skill names and descriptions. Full skill content is loaded on demand through the `load_skill` tool.

Default example skills include:

* `python-debug`
* `code-review`
* `refactor`
* `test-failure`

List skills:

```text
/skills
```

Load a skill during a task:

```text
Use load_skill to load the python-debug skill and summarize its workflow.
```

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

Install development dependencies and run the test suite:

```bash
pip install -e ".[dev]"
pytest
```

The test suite covers the agent loop, tools, memory, tracing, permission classification, sandbox boundaries, skill loading, session handling, LiteLLM integration, and evaluation metrics.

## Evaluation

Compute engineering metrics from existing run data without invoking LLMs:

```bash
python -m corecoder.eval
```

Example output:

```text
run_count: 12
avg_tool_calls: 3.25
error_rate: 16.67%
permission_block_count: 2
trace_completeness: 100.00%
memory_update_count: 12
skill_count: 4
```

Metrics include task count, average tool calls per task, error rate, permission block count, trace field completeness, memory update count, and available skill count.

The evaluation module is read-only: it reads existing runtime artifacts and does not create or modify `.corecoder` data.

## Design Notes

* Run Trace records every user task for auditability.
* Project Memory records engineering-relevant tasks only to reduce long-term memory pollution.
* Skill content is loaded on demand through `load_skill`; only skill names and descriptions are added to the system prompt.
* Permission checks are applied before shell execution and do not expose bypass parameters to the model.
* Workspace Sandbox provides a lightweight project-directory boundary, not full process isolation.
* Evaluation is offline and does not call LLM APIs.

## License

MIT. This project builds engineering extensions on top of an MIT-licensed lightweight coding-agent runtime. The added modules focus on project memory, run tracing, command permission control, workspace-level sandboxing, reusable skills, and evaluation.
