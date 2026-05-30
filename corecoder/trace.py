"""Run logging for agent execution traceability.

CoreCoder as a lightweight coding agent runtime needs run logging to:
- Audit agent execution process for task review
- Support failure analysis and root cause tracking
- Provide data for evaluation metrics
"""

import json
import os
import re
import time
import uuid
from pathlib import Path


class RunRecorder:
    """Record and query agent run logs."""

    def __init__(self, path: str = ".corecoder/runs/runs.jsonl"):
        self.path = Path(path)
        self.active_runs: dict[str, dict] = {}
        self._init_if_not_exists()

    def start_run(self, user_task: str) -> str:
        """Create new run in memory, return run_id."""
        run_id = f"run_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        self.active_runs[run_id] = {
            "run_id": run_id,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "start_time": time.time(),
            "user_task": user_task,
            "tool_calls": [],
        }
        return run_id

    def record_tool_call(self, run_id: str, name: str, arguments: dict, result: str):
        """Record tool call to active run."""
        if run_id in self.active_runs:
            self.active_runs[run_id]["tool_calls"].append({
                "name": name,
                "arguments_summary": self._truncate(self._sanitize(str(arguments)), 100),
                "result_summary": self._truncate(self._sanitize(result), 200),
                "error_detected": self.detect_error(result),
            })

    def end_run(self, run_id: str, changed_files: list[str], error_detected: bool, final_response: str):
        """End run and append to JSONL file."""
        if run_id not in self.active_runs:
            return

        run = self.active_runs[run_id]
        run["end_time"] = time.time()
        run["duration_seconds"] = round(run["end_time"] - run["start_time"], 2)
        run["changed_files"] = changed_files
        run["error_detected"] = error_detected
        run["final_response_summary"] = self._truncate(self._sanitize(final_response), 500)

        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(run, ensure_ascii=False) + "\n")

        del self.active_runs[run_id]

    def list_runs(self, limit: int = 5) -> list[dict]:
        """Read recent run records from JSONL."""
        if not self.path.exists():
            return []

        runs = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    runs.append(json.loads(line.strip()))
                except json.JSONDecodeError:
                    continue

        return runs[-limit:][::-1]

    def detect_error(self, text: str) -> bool:
        """Detect explicit error signals in text (case-insensitive).

        Uses specific patterns to avoid false positives on normal text
        that mentions errors, exceptions, or tracebacks in passing
        (e.g., skill instructions, documentation).
        """
        if not text:
            return False
        lower = text.lower()
        patterns = [
            "error:",
            "exception:",
            "traceback (most recent call last)",
            "[exit code:",
            "timed out after",
            "sub-agent error:",
        ]
        return any(p in lower for p in patterns)

    def _sanitize(self, text: str) -> str:
        """Filter sensitive information, preserve original key case."""
        if not text:
            return ""

        text = re.sub(r'sk-[a-zA-Z0-9]{20,}', 'sk-***', text, flags=re.IGNORECASE)

        sensitive_keys = [
            'api_key', 'token', 'password', 'passwd', 'pwd', 'secret',
            'credential', 'authorization', 'auth', 'openai_api_key',
            'deepseek_api_key', 'db_pass'
        ]
        for key in sensitive_keys:
            pattern = rf"(?i)\b({re.escape(key)})\s*=\s*[\'\"]?[^\'\"\s]+[\'\"]?"
            text = re.sub(pattern, lambda m: f"{m.group(1)}=***", text)

        return text

    def _truncate(self, text: str, max_len: int) -> str:
        """Truncate text to max_len."""
        if len(text) <= max_len:
            return text
        return text[:max_len] + "..."

    def _init_if_not_exists(self):
        """Initialize directory and file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()