"""Core agent loop.

This is the heart of CoreCoder.  The pattern is simple:

    user message -> LLM (with tools) -> tool calls? -> execute -> loop
                                      -> text reply? -> return to user

It keeps looping until the LLM responds with plain text (no tool calls),
which means it's done working and ready to report back.
"""

import concurrent.futures
import os

from .llm import LLM
from .tools import ALL_TOOLS, get_tool
from .tools.base import Tool
from .tools.agent import AgentTool
from .tools.edit import _changed_files
from .prompt import system_prompt
from .context import ContextManager
from .memory import Memory, should_record_task
from .trace import RunRecorder


class Agent:
    def __init__(
        self,
        llm: LLM,
        tools: list[Tool] | None = None,
        max_context_tokens: int = 128_000,
        max_rounds: int = 50,
    ):
        self.llm = llm
        self.tools = tools if tools is not None else ALL_TOOLS
        self.messages: list[dict] = []
        self.context = ContextManager(max_tokens=max_context_tokens)
        self.max_rounds = max_rounds
        self._system = system_prompt(self.tools)
        self.memory = Memory()

        for t in self.tools:
            if isinstance(t, AgentTool):
                t._parent_agent = self

    def _full_messages(self) -> list[dict]:
        from .skills import skills_summary

        memory_summary = self.memory.get_summary(max_history=3, full=False)
        if memory_summary:
            system = f"{self._system}\n\n# Project Memory\n{memory_summary}"
        else:
            system = self._system

        skill_summary = skills_summary()
        if skill_summary:
            system = (
                f"{system}\n\n# Skills\n"
                f"Available skills are reusable task instructions. "
                f"Use load_skill(name=...) when a task matches.\n"
                f"{skill_summary}"
            )

        return [{"role": "system", "content": system}] + self.messages

    def _tool_schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools]

    def chat(self, user_input: str, on_token=None, on_tool=None) -> str:
        """Process one user message. May involve multiple LLM/tool rounds."""
        # Initialize trace
        recorder = RunRecorder()
        run_id = recorder.start_run(user_input)

        current_tool_results: list[str] = []
        before_files = set(_changed_files)
        tool_used = False

        def finish(response: str, force_error: bool = False) -> str:
            """Common cleanup logic."""
            after_files = set(_changed_files)
            changed_files = []

            for f in sorted(after_files - before_files):
                try:
                    rel_path = os.path.relpath(f, os.getcwd())
                    changed_files.append(rel_path)
                except ValueError:
                    changed_files.append(f)

            has_error = force_error or recorder.detect_error(response) or any(
                recorder.detect_error(r) for r in current_tool_results
            )

            recorder.end_run(run_id, changed_files, has_error, response)

            if should_record_task(user_input, changed_files=changed_files,
                                  tool_used=tool_used, has_error=has_error):
                self.memory.update(task=user_input, response=response,
                                   changed_files=changed_files, has_error=has_error)

            return response

        self.messages.append({"role": "user", "content": user_input})
        self.context.maybe_compress(self.messages, self.llm)

        for _ in range(self.max_rounds):
            resp = self.llm.chat(
                messages=self._full_messages(),
                tools=self._tool_schemas(),
                on_token=on_token,
            )

            if not resp.tool_calls:
                self.messages.append(resp.message)
                return finish(resp.content)

            self.messages.append(resp.message)
            tool_used = True

            if len(resp.tool_calls) == 1:
                tc = resp.tool_calls[0]
                if on_tool:
                    on_tool(tc.name, tc.arguments)
                result = self._exec_tool(tc)
                current_tool_results.append(result)
                recorder.record_tool_call(run_id, tc.name, tc.arguments, result)
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })
            else:
                if on_tool:
                    for tc in resp.tool_calls:
                        on_tool(tc.name, tc.arguments)

                results = self._exec_tools_parallel(resp.tool_calls)

                for tc, result in zip(resp.tool_calls, results):
                    current_tool_results.append(result)
                    recorder.record_tool_call(run_id, tc.name, tc.arguments, result)
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })

            self.context.maybe_compress(self.messages, self.llm)

        return finish("(reached maximum tool-call rounds)", force_error=True)

    def _exec_tool(self, tc) -> str:
        """Execute a single tool call, returning the result string."""
        tool = get_tool(tc.name)
        if tool is None:
            return f"Error: unknown tool '{tc.name}'"
        try:
            return tool.execute(**tc.arguments)
        except TypeError as e:
            return f"Error: bad arguments for {tc.name}: {e}"
        except Exception as e:
            return f"Error executing {tc.name}: {e}"

    def _exec_tools_parallel(self, tool_calls, on_tool=None) -> list[str]:
        """Run multiple tool calls concurrently using threads.

        This is inspired by Claude Code's StreamingToolExecutor which starts
        executing tools while the model is still generating.  We simplify to:
        when the model returns N tool calls at once, run them in parallel.
        """
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(self._exec_tool, tc) for tc in tool_calls]
            return [f.result() for f in futures]

    def reset(self):
        """Clear conversation history."""
        self.messages.clear()