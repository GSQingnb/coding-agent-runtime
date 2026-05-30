"""Tests for sandbox module."""

from pathlib import Path

from corecoder.sandbox import (
    SandboxError,
    sandbox_enabled,
    workspace_root,
    ensure_workspace_path,
    is_protected_path,
    validate_bash_command,
)
from corecoder.tools import get_tool


def _enable_sandbox(monkeypatch, ws_root):
    """Helper to enable sandbox with a specific workspace root."""
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(ws_root))


# --- sandbox config tests ---

def test_sandbox_enabled_default(monkeypatch):
    monkeypatch.delenv("CORECODER_SANDBOX", raising=False)
    assert sandbox_enabled() is True


def test_sandbox_disabled_when_off(monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    assert sandbox_enabled() is False


def test_workspace_root_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))
    # sandbox must be on for workspace_root to be meaningful
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    assert workspace_root() == tmp_path.resolve()


# --- ensure_workspace_path tests ---

def test_ensure_workspace_path_allows_internal(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    internal = tmp_path / "test.py"
    internal.write_text("content")

    resolved = ensure_workspace_path(str(internal))
    assert resolved == internal.resolve()


def test_ensure_workspace_path_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    external = tmp_path / ".." / "outside.txt"

    try:
        ensure_workspace_path(str(external))
        assert False, "should have raised SandboxError"
    except SandboxError as e:
        assert "outside workspace" in str(e)


def test_ensure_workspace_path_blocks_parent_traversal(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)

    try:
        ensure_workspace_path("../etc/passwd")
        assert False, "should have raised SandboxError"
    except SandboxError:
        pass


def test_sandbox_off_allows_external_path(tmp_path, monkeypatch):
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    # should not raise
    ensure_workspace_path(str(tmp_path / ".." / "anything"))


# --- is_protected_path tests ---

def test_is_protected_path_dotenv(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=xxx")
    assert is_protected_path(env_file) is True


def test_is_protected_path_dotenv_example(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    example = tmp_path / ".env.example"
    example.write_text("KEY=")
    assert is_protected_path(example) is False


def test_is_protected_path_dotenv_production(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    prod = tmp_path / ".env.production"
    prod.write_text("SECRET=xxx")
    assert is_protected_path(prod) is True


def test_is_protected_path_id_rsa(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    key_file = tmp_path / "id_rsa"
    key_file.write_text("PRIVATE KEY")
    assert is_protected_path(key_file) is True


def test_is_protected_path_pem(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    cert = tmp_path / "server.pem"
    cert.write_text("CERTIFICATE")
    assert is_protected_path(cert) is True


def test_is_protected_path_key(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    key_file = tmp_path / "secret.key"
    key_file.write_text("KEY DATA")
    assert is_protected_path(key_file) is True


# --- validate_bash_command tests ---

def test_validate_bash_command_blocks_cd_parent(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, reason = validate_bash_command("cd ..")
    assert ok is False


def test_validate_bash_command_blocks_cd_home(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, reason = validate_bash_command("cd ~")
    assert ok is False


def test_validate_bash_command_blocks_home_access(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, _ = validate_bash_command("cat ~/.ssh/id_rsa")
    assert ok is False


def test_validate_bash_command_allows_normal_commands(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    assert validate_bash_command("pytest")[0] is True
    assert validate_bash_command("git status")[0] is True
    assert validate_bash_command("python -m pytest -v")[0] is True
    assert validate_bash_command("echo hello")[0] is True


def test_validate_bash_command_blocks_etc_access(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, _ = validate_bash_command("cat /etc/passwd")
    assert ok is False


# --- Tool integration tests ---

def test_read_file_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    read_tool = get_tool("read_file")
    result = read_tool.execute(file_path="../outside.txt")
    assert "Blocked:" in result


def test_write_file_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    write_tool = get_tool("write_file")
    result = write_tool.execute(file_path="../outside.txt", content="test")
    assert "Blocked:" in result


def test_edit_file_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    edit_tool = get_tool("edit_file")
    result = edit_tool.execute(file_path="../outside.txt", old_string="a", new_string="b")
    assert "Blocked:" in result


def test_grep_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    grep_tool = get_tool("grep")
    result = grep_tool.execute(pattern="test", path="../")
    assert "Blocked:" in result


def test_glob_blocks_external(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    glob_tool = get_tool("glob")
    result = glob_tool.execute(pattern="*", path="../")
    assert "Blocked:" in result


def test_bash_blocks_sandbox_violation(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    bash_tool = get_tool("bash")
    result = bash_tool.execute(command="cd ..")
    assert "Blocked:" in result
    assert "sandbox violation" in result


def test_bash_allows_normal_command(tmp_path, monkeypatch):
    import os
    _enable_sandbox(monkeypatch, os.getcwd())
    bash_tool = get_tool("bash")
    result = bash_tool.execute(command="echo hello")
    assert "hello" in result or "(no output)" in result


def test_read_file_allows_internal(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    test_file = tmp_path / "readme.txt"
    test_file.write_text("hello world")

    read_tool = get_tool("read_file")
    result = read_tool.execute(file_path=str(test_file))
    assert "hello world" in result


def test_ensure_workspace_path_blocks_protected_dotenv(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    dotenv = tmp_path / ".env"
    dotenv.write_text("SECRET=xxx")

    try:
        ensure_workspace_path(str(dotenv))
        assert False, "should have raised SandboxError"
    except SandboxError as e:
        assert "protected path" in str(e).lower()


def test_ensure_workspace_path_allows_dotenv_example(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    example = tmp_path / ".env.example"
    example.write_text("KEY=")

    # Should not raise
    resolved = ensure_workspace_path(str(example))
    assert resolved == example.resolve()


def test_validate_bash_command_blocks_windows_users(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, _ = validate_bash_command("dir C:\\Users\\admin")
    assert ok is False


def test_validate_bash_command_blocks_windows_system(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    ok, _ = validate_bash_command("dir C:\\Windows\\System32")
    assert ok is False


def test_validate_bash_command_cwd_outside_workspace(tmp_path, monkeypatch):
    _enable_sandbox(monkeypatch, tmp_path)
    outside = str(tmp_path / "..")
    ok, _ = validate_bash_command("echo test", cwd=outside)
    assert ok is False