"""Tests for memory module."""

import json
import tempfile
from pathlib import Path

from corecoder.memory import Memory, should_record_task


def test_memory_init_creates_file(tmp_path):
    """Initialize memory should create directory and file."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    assert memory_path.exists()
    assert memory_path.parent.is_dir()


def test_memory_load_returns_schema(tmp_path):
    """Load should return data with all required keys."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    data = memory.load()

    assert "project_summary" in data
    assert "task_history" in data
    assert "decisions" in data
    assert "known_errors" in data
    assert isinstance(data["task_history"], list)
    assert isinstance(data["decisions"], list)
    assert isinstance(data["known_errors"], list)


def test_memory_update_adds_task(tmp_path):
    """Update should append task to history."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    memory.update(
        task="test task",
        response="test response",
        changed_files=["file1.py"],
        has_error=False
    )

    data = memory.load()
    assert len(data["task_history"]) == 1
    assert data["task_history"][0]["user_task"] == "test task"
    assert data["task_history"][0]["changed_files"] == ["file1.py"]
    assert data["task_history"][0]["error_detected"] is False


def test_memory_get_summary_truncates(tmp_path):
    """Summary should respect max_history limit."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    for i in range(10):
        memory.update(
            task=f"task {i}",
            response=f"response {i}",
            changed_files=[f"file{i}.py"],
            has_error=False
        )

    summary = memory.get_summary(max_history=3, full=False)
    assert "task 9" in summary
    assert "task 0" not in summary


def test_memory_sanitizes_api_keys(tmp_path):
    """Sanitize should filter API keys."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    text = "sk-abc1234567890defghijklmnopqrstuvwxyz and api_key=secret123"
    sanitized = memory._sanitize(text)

    assert "sk-***" in sanitized
    assert "sk-abc123" not in sanitized
    assert "api_key=***" in sanitized
    assert "secret123" not in sanitized


def test_memory_sanitizes_env_values(tmp_path):
    """Sanitize should filter environment variable values."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    text = "DB_HOST=localhost DB_PASS=secret123 API_KEY=sk-xyz"
    sanitized = memory._sanitize(text)

    assert "DB_HOST=***" in sanitized
    assert "DB_PASS=***" in sanitized
    assert "API_KEY=***" in sanitized
    assert "secret123" not in sanitized
    assert "sk-xyz" not in sanitized


def test_memory_handles_missing_dir(tmp_path):
    """Should handle missing directory gracefully."""
    memory_path = tmp_path / "nested" / "path" / "memory.json"
    memory = Memory(path=str(memory_path))

    assert memory_path.exists()
    assert memory.load() is not None


def test_memory_summary_includes_recent_tasks(tmp_path):
    """Full summary should include task details."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    memory.update(
        task="fix bug in parser",
        response="Fixed the parsing issue",
        changed_files=["parser.py", "tests/test_parser.py"],
        has_error=True
    )

    summary = memory.get_summary(max_history=5, full=True)

    assert "Recent Tasks" in summary
    assert "fix bug in parser" in summary
    assert "parser.py" in summary
    assert "Error: yes" in summary


def test_memory_detects_errors_in_response(tmp_path):
    """Should detect explicit error signals in text."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    assert memory._detect_error("Error: failed to parse") is True
    assert memory._detect_error("exception: ValueError") is True
    assert memory._detect_error("Traceback (most recent call last)") is True
    assert memory._detect_error("command timed out after 120s") is True
    assert memory._detect_error("process [exit code: 1]") is True
    assert memory._detect_error("Success: all tests passed") is False
    assert memory._detect_error("") is False


def test_memory_sanitize_truncates_long_text(tmp_path):
    """Sanitize should truncate text longer than 500 chars."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    long_text = "x" * 1000
    sanitized = memory._sanitize(long_text)

    assert len(sanitized) <= 503  # 500 + "..."


def test_detect_error_finds_explicit_signals(tmp_path):
    """Should detect explicit error signals."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    assert memory._detect_error("Error: failed to parse") is True
    assert memory._detect_error("exception: ValueError") is True
    assert memory._detect_error("Traceback (most recent call last):\n  File ...") is True
    assert memory._detect_error("command timed out after 120s") is True
    assert memory._detect_error("process returned [exit code: 1]") is True


def test_detect_error_ignores_normal_text(tmp_path):
    """Should not flag normal text that mentions error-related terms."""
    memory_path = tmp_path / ".corecoder" / "memory" / "memory.json"
    memory = Memory(path=str(memory_path))

    # Skill instruction text about debugging
    skill_text = (
        "Use this skill when the task involves Python exceptions, "
        "failing tests, import errors, or runtime errors."
    )
    assert memory._detect_error(skill_text) is False

    # Normal explanation
    assert memory._detect_error("Read the traceback carefully to find the bug.") is False
    assert memory._detect_error("The test failed due to a missing import.") is False
    assert memory._detect_error("Handle errors gracefully in production.") is False


def test_should_record_task_with_changed_files(tmp_path):
    """Tasks with changed files should be recorded."""
    assert should_record_task("chat about weather", changed_files=["main.py"]) is True


def test_should_record_task_with_tool_used(tmp_path):
    """Tasks that used tools should be recorded."""
    assert should_record_task("what is your name", tool_used=True) is True


def test_should_record_task_with_error(tmp_path):
    """Tasks with errors should be recorded."""
    assert should_record_task("casual chat", has_error=True) is True


def test_should_record_task_with_engineering_keywords(tmp_path):
    """Tasks with engineering keywords should be recorded."""
    assert should_record_task("fix the broken test") is True
    assert should_record_task("implement a new feature") is True
    assert should_record_task("debug the import error") is True
    assert should_record_task("add error handling") is True
    assert should_record_task("read the config file") is True


def test_should_record_task_rejects_casual_chat(tmp_path):
    """Casual conversation should not be recorded."""
    assert should_record_task("what is your name") is False
    assert should_record_task("how are you today") is False
    assert should_record_task("tell me a joke") is False