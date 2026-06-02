"""Tests for executor module."""

import os
import subprocess
from pathlib import Path

from corecoder.executor import (
    ExecutionResult,
    LocalExecutor,
    DockerExecutor,
    get_executor,
)


# --- get_executor tests ---

def test_get_executor_defaults_to_local(monkeypatch):
    monkeypatch.delenv("CORECODER_EXECUTOR", raising=False)
    ex = get_executor()
    assert isinstance(ex, LocalExecutor)


def test_get_executor_docker_from_env(monkeypatch):
    monkeypatch.setenv("CORECODER_EXECUTOR", "docker")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(Path.cwd()))
    ex = get_executor()
    assert isinstance(ex, DockerExecutor)


# --- LocalExecutor tests ---

def test_local_executor_returns_stdout(tmp_path):
    ex = LocalExecutor()
    result = ex.run("echo hello", cwd=tmp_path, timeout=10)
    assert result.stdout.strip() == "hello"
    assert result.returncode == 0


def test_local_executor_returns_stderr(tmp_path):
    ex = LocalExecutor()
    # Redirect echo to stderr
    result = ex.run("echo error 1>&2", cwd=tmp_path, timeout=10)
    assert "error" in result.stderr


def test_local_executor_returns_returncode(tmp_path):
    ex = LocalExecutor()
    result = ex.run("exit 42", cwd=tmp_path, timeout=10)
    assert result.returncode == 42


def test_local_executor_timeout(tmp_path):
    import sys
    ex = LocalExecutor()
    # Cross-platform long-running command: python -c "import time; time.sleep(10)"
    cmd = f"{sys.executable} -c \"import time; time.sleep(10)\""
    result = ex.run(cmd, cwd=tmp_path, timeout=1)
    assert result.timed_out is True


def test_local_executor_inherits_env(tmp_path):
    import sys
    ex = LocalExecutor()
    env = dict(os.environ)
    env["TEST_VAR"] = "hello"
    cmd = f"{sys.executable} -c \"import os; print(os.environ['TEST_VAR'])\""
    result = ex.run(cmd, cwd=tmp_path, timeout=10, env=env)
    assert "hello" in result.stdout


# --- DockerExecutor tests (all monkeypatched, no real Docker) ---

def test_docker_executor_constructs_command(tmp_path, monkeypatch):
    """Docker run command should include all expected flags."""
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    ex.run("echo hello", cwd=tmp_path, timeout=10)

    cmd = captured_cmd[0]
    assert cmd[0] == "docker"
    assert "run" in cmd
    assert "--rm" in cmd
    assert "--network=none" in cmd
    assert ":/workspace" in cmd[cmd.index("-v") + 1]
    assert "/workspace" in cmd[cmd.index("-w") + 1]
    assert "sh" in cmd
    assert "-lc" in cmd
    assert "echo hello" in cmd


def test_docker_executor_uses_network_none(tmp_path, monkeypatch):
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor(network="none")
    ex.run("true", cwd=tmp_path, timeout=10)

    assert "--network=none" in captured_cmd[0]


def test_docker_executor_mounts_workspace_root(tmp_path, monkeypatch):
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    ex.run("true", cwd=tmp_path, timeout=10)

    mount_arg = None
    for i, arg in enumerate(captured_cmd[0]):
        if arg == "-v":
            mount_arg = captured_cmd[0][i + 1]
            break
    assert mount_arg is not None
    assert f"{tmp_path}:/workspace" in mount_arg


def test_docker_executor_no_env_vars_injected(tmp_path, monkeypatch):
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    ex.run("true", cwd=tmp_path, timeout=10)

    cmd = captured_cmd[0]
    # Should not have -e or --env-file flags
    has_env = any(arg == "-e" or arg.startswith("--env-file") for arg in cmd)
    assert has_env is False


def test_docker_executor_handles_docker_not_found(tmp_path, monkeypatch):
    def fake_run(cmd, **kwargs):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    result = ex.run("echo hello", cwd=tmp_path, timeout=10)

    assert "docker" in result.stderr.lower()
    assert result.returncode == 1


def test_docker_executor_parses_stdout(tmp_path, monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="hello world", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    result = ex.run("echo hello world", cwd=tmp_path, timeout=10)

    assert result.stdout == "hello world"
    assert result.returncode == 0


def test_docker_executor_parses_stderr(tmp_path, monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="permission denied")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    result = ex.run("bad command", cwd=tmp_path, timeout=10)

    assert result.stderr == "permission denied"
    assert result.returncode == 1


def test_docker_executor_timeout(tmp_path, monkeypatch):
    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 5)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    result = ex.run("sleep 100", cwd=tmp_path, timeout=1)

    assert result.timed_out is True
    assert result.returncode == 1


def test_docker_executor_cwd_maps_to_container_path(tmp_path, monkeypatch):
    """Host cwd inside workspace should map to /workspace/<relative>."""
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    subdir = tmp_path / "tests"
    subdir.mkdir()

    ex = DockerExecutor()
    ex.run("pytest", cwd=subdir, timeout=10)

    workdir = None
    for i, arg in enumerate(captured_cmd[0]):
        if arg == "-w":
            workdir = captured_cmd[0][i + 1]
            break
    assert workdir == "/workspace/tests"


def test_docker_executor_cwd_at_workspace_root(tmp_path, monkeypatch):
    """Host cwd at workspace root should map to /workspace."""
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    ex.run("ls", cwd=tmp_path, timeout=10)

    workdir = None
    for i, arg in enumerate(captured_cmd[0]):
        if arg == "-w":
            workdir = captured_cmd[0][i + 1]
            break
    assert workdir == "/workspace"


def test_docker_executor_blocks_cwd_outside_workspace(tmp_path, monkeypatch):
    """cwd outside workspace should return error without calling docker."""
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))
    outside = tmp_path.parent

    ex = DockerExecutor()
    result = ex.run("ls", cwd=outside, timeout=10)

    assert result.returncode == 1
    assert "outside workspace" in result.stderr.lower()


# --- bash.py integration tests ---

def test_bash_tool_uses_local_executor(tmp_path, monkeypatch):
    """BashTool in local mode should execute commands normally."""
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    monkeypatch.setenv("CORECODER_EXECUTOR", "local")

    from corecoder.tools import get_tool
    bash_tool = get_tool("bash")
    result = bash_tool.execute(command="echo hello")
    assert "hello" in result


def test_bash_tool_permission_blocks_before_executor(tmp_path, monkeypatch):
    """Permission block should prevent executor from running."""
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    monkeypatch.setenv("CORECODER_EXECUTOR", "local")

    from corecoder.tools import get_tool
    bash_tool = get_tool("bash")
    result = bash_tool.execute(command="rm -rf /tmp/x")

    assert "Blocked:" in result
    assert "recursive delete" in result


def test_bash_tool_sandbox_blocks_before_executor(tmp_path, monkeypatch):
    """Sandbox block should prevent executor from running."""
    monkeypatch.setenv("CORECODER_SANDBOX", "workspace")
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    from corecoder.tools import get_tool
    bash_tool = get_tool("bash")
    result = bash_tool.execute(command="cd ..")

    assert "Blocked:" in result
    assert "sandbox violation" in result


def test_bash_tool_output_format_compatible(tmp_path, monkeypatch):
    """bash tool output should be compatible with executor integration."""
    monkeypatch.setenv("CORECODER_SANDBOX", "off")
    monkeypatch.setenv("CORECODER_EXECUTOR", "local")

    from corecoder.tools import get_tool
    bash_tool = get_tool("bash")

    # Normal output
    result = bash_tool.execute(command="echo hello")
    assert "hello" in result

    # Error code
    result = bash_tool.execute(command="exit 1")
    assert "[exit code: 1]" in result


def test_docker_executor_default_image(tmp_path, monkeypatch):
    """Default image should be python:3.11-slim."""
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor()
    ex.run("true", cwd=tmp_path, timeout=10)

    # Image should be the last argument before sh -lc
    cmd = captured_cmd[0]
    sh_idx = cmd.index("sh")
    assert cmd[sh_idx - 1] == "python:3.11-slim"


def test_docker_executor_custom_image(tmp_path, monkeypatch):
    """Should use image from CORECODER_DOCKER_IMAGE env var."""
    captured_cmd = []

    def fake_run(cmd, **kwargs):
        captured_cmd.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CORECODER_WORKSPACE_ROOT", str(tmp_path))

    ex = DockerExecutor(image="ubuntu:22.04")
    ex.run("true", cwd=tmp_path, timeout=10)

    cmd = captured_cmd[0]
    sh_idx = cmd.index("sh")
    assert cmd[sh_idx - 1] == "ubuntu:22.04"