"""Project memory for persistent state across long-running tasks.

CoreCoder as a lightweight coding agent runtime needs project-level memory to:
- Maintain context across long conversations
- Preserve project state across sessions
- Track task history, decisions, and known errors
"""

import json
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

_MEMORY_SCHEMA = {
    "project_summary": "",
    "task_history": [],
    "decisions": [],
    "known_errors": [],
}

# Error detection patterns - match explicit failure signals only.
# Avoid matching standalone words like "error", "exception", "failed"
# that appear in normal explanatory text (e.g., skill instructions).
_ERROR_PATTERNS = [
    "error:",
    "exception:",
    "traceback (most recent call last)",
    "[exit code:",
    "timed out after",
    "sub-agent error:",
]

# Engineering keywords for should_record_task
_ENGINEERING_KEYWORDS = [
    "fix", "bug", "error", "test", "pytest", "debug", "refactor",
    "implement", "add ", "update", "modify", "read", "analyze",
    "review", "skill", "load_skill", "install", "build", "deploy",
    "代码", "测试", "修复", "调试", "实现", "修改", "分析", "读取",
]

# Patterns for sensitive information filtering
_API_KEY_PATTERNS = [
    (r'sk-[a-zA-Z0-9]{20,}', 'sk-***'),
]


class Memory:
    """Project memory manager for persistent state."""

    def __init__(self, path: str = ".corecoder/memory/memory.json"):
        self.path = Path(path)
        self._init_if_not_exists()

    def load(self) -> dict:
        """Load memory data from file."""
        if not self.path.exists():
            return _MEMORY_SCHEMA.copy()

        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Ensure all required keys exist
            for key in _MEMORY_SCHEMA:
                if key not in data:
                    data[key] = _MEMORY_SCHEMA[key]
            return data
        except (json.JSONDecodeError, KeyError):
            return _MEMORY_SCHEMA.copy()

    def update(self, task: str, response: str, changed_files: list[str], has_error: bool):
        """Append task history entry."""
        data = self.load()

        sanitized_response = self._sanitize(response)

        entry = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "user_task": self._sanitize(task)[:200],
            "response_summary": sanitized_response[:500],
            "changed_files": changed_files,
            "error_detected": has_error,
        }

        data["task_history"].append(entry)
        self._save(data)

    def get_summary(self, max_history: int = 5, full: bool = False) -> str:
        """Generate memory summary."""
        data = self.load()

        if full:
            return self._full_summary(data, max_history)
        else:
            return self._compact_summary(data, max_history)

    def _init_if_not_exists(self):
        """Initialize directory and file if not exist."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._save(_MEMORY_SCHEMA.copy())

    def _save(self, data: dict):
        """Save data to file."""
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _sanitize(self, text: str) -> str:
        """Filter sensitive information."""
        if not text:
            return ""

        # Filter environment variable values first (preserve original key case)
        text = re.sub(
            r"(?i)\b([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[\'\"]?[^\'\"\s]+[\'\"]?",
            lambda m: f"{m.group(1)}=***",
            text,
        )

        # Filter sk- API keys
        for pattern, replacement in _API_KEY_PATTERNS:
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        # Truncate long text
        if len(text) > 500:
            text = text[:500] + "..."

        return text

    def _detect_error(self, text: str) -> bool:
        """Detect explicit error signals in text."""
        if not text:
            return False

        lower = text.lower()
        for pattern in _ERROR_PATTERNS:
            if pattern in lower:
                return True
        return False

    def _full_summary(self, data: dict, max_history: int) -> str:
        """Generate full summary for display."""
        lines = ["Project Memory Summary", "-" * 60, ""]

        # Project summary
        if data.get("project_summary"):
            lines.append(f"Project Summary:\n{data['project_summary']}\n")
        else:
            lines.append("Project Summary:\n(no summary yet)\n")

        # Recent tasks
        lines.append(f"Recent Tasks (last {max_history}):")
        tasks = data.get("task_history", [])[-max_history:]
        if tasks:
            for i, task in enumerate(reversed(tasks), 1):
                files = task.get("changed_files", [])
                files_str = ", ".join(files) if files else "none"
                error_str = "yes" if task.get("error_detected") else "no"
                lines.append(f"{i}. [{task.get('timestamp', '')}] {task.get('user_task', '')}")
                lines.append(f"   Files: {files_str}")
                lines.append(f"   Error: {error_str}\n")
        else:
            lines.append("(no tasks recorded)\n")

        # Decisions
        lines.append(f"Decisions (last {max_history}):")
        decisions = data.get("decisions", [])[-max_history:]
        if decisions:
            for i, decision in enumerate(reversed(decisions), 1):
                lines.append(f"{i}. [{decision.get('timestamp', '')}] {decision.get('decision', '')}")
                lines.append(f"   Reason: {decision.get('reason', '')}\n")
        else:
            lines.append("(no decisions recorded)\n")

        # Known errors
        lines.append(f"Known Errors (last {max_history}):")
        errors = data.get("known_errors", [])[-max_history:]
        if errors:
            for i, error in enumerate(reversed(errors), 1):
                lines.append(f"{i}. [{error.get('timestamp', '')}] {error.get('error', '')}")
                lines.append(f"   Context: {error.get('context', '')}")
                resolution = error.get("resolution", "pending")
                lines.append(f"   Resolution: {resolution}\n")
        else:
            lines.append("(no known errors recorded)\n")

        lines.append(f"Memory file: {self.path}")

        return "\n".join(lines)

    def _compact_summary(self, data: dict, max_history: int) -> str:
        """Generate compact summary for system prompt."""
        lines = []

        # Project summary
        if data.get("project_summary"):
            lines.append(f"Project: {data['project_summary']}")

        # Recent tasks
        tasks = data.get("task_history", [])[-max_history:]
        if tasks:
            lines.append("Recent tasks:")
            for task in tasks:
                files = task.get("changed_files", [])
                files_str = ", ".join(files[-3:]) if files else "none"
                lines.append(f"- [{task.get('timestamp', '').split()[-1]}] {task.get('user_task', '')}")
                lines.append(f"  Files: {files_str}")

        # Known errors
        errors = data.get("known_errors", [])[-max_history:]
        if errors:
            lines.append("Known errors:")
            for error in errors:
                lines.append(f"- {error.get('error', '')}")

        return "\n".join(lines) if lines else ""


def should_record_task(user_task: str, changed_files: list[str] | None = None,
                       tool_used: bool = False, has_error: bool = False) -> bool:
    """Determine whether a task should be recorded in project memory.

    Filters out casual conversation and non-engineering queries.
    Records tasks that modify files, use tools, produce errors, or
    contain engineering keywords.
    """
    if has_error:
        return True

    if changed_files and len(changed_files) > 0:
        return True

    if tool_used:
        return True

    lower = user_task.lower()
    for kw in _ENGINEERING_KEYWORDS:
        if kw in lower:
            return True

    return False