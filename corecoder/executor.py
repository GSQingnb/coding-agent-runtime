"""Command execution backends: local subprocess and Docker container.

Provides two execution modes for BashTool:
  local  – default, subprocess.run in the current environment
  docker – optional, commands run inside a Docker container

Set CORECODER_EXECUTOR=docker to enable container-based execution.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .sandbox import workspace_root, ensure_workspace_path, SandboxError


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False


class LocalExecutor:
    """Execute commands via subprocess in the host environment."""

    def run(self, command: str, cwd: Path, timeout: int, env: dict | None = None) -> ExecutionResult:
        try:
            proc = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(cwd),
                env=env,
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                stdout="",
                stderr=f"timed out after {timeout}s",
                returncode=1,
                timed_out=True,
            )
        return ExecutionResult(
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            returncode=proc.returncode,
        )


class DockerExecutor:
    """Execute commands inside a Docker container.

    The workspace root is mounted at /workspace. The host cwd is mapped
    to the corresponding path inside the container. No host environment
    variables are injected. Network is disabled by default.

    This is a container-level execution backend, not a fully isolated
    sandbox. The container shares the host kernel.
    """

    def __init__(self, image: str = "python:3.11-slim", network: str = "none"):
        self.image = image
        self.network = network
        self._workspace = workspace_root()

    def run(self, command: str, cwd: Path, timeout: int) -> ExecutionResult:
        # Validate cwd is within workspace
        cwd_resolved = cwd.resolve()
        try:
            cwd_resolved.relative_to(self._workspace)
        except ValueError:
            return ExecutionResult(
                stdout="",
                stderr="Blocked: cwd outside workspace",
                returncode=1,
            )

        # Map host cwd to container path
        try:
            rel = cwd_resolved.relative_to(self._workspace)
        except ValueError:
            rel = Path(".")

        container_cwd = "/workspace"
        if str(rel) != ".":
            container_cwd = f"/workspace/{rel}"

        docker_cmd = [
            "docker", "run", "--rm",
            f"--network={self.network}",
            "-v", f"{self._workspace}:/workspace",
            "-w", container_cwd,
            self.image,
            "sh", "-lc", command,
        ]

        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return ExecutionResult(
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
                returncode=proc.returncode,
            )
        except FileNotFoundError:
            return ExecutionResult(
                stdout="",
                stderr="Error: docker is not installed or not in PATH",
                returncode=1,
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                stdout="",
                stderr=f"timed out after {timeout}s",
                returncode=1,
                timed_out=True,
            )


def get_executor() -> LocalExecutor | DockerExecutor:
    """Return the configured executor based on CORECODER_EXECUTOR."""
    mode = os.environ.get("CORECODER_EXECUTOR", "local")
    if mode == "docker":
        image = os.environ.get("CORECODER_DOCKER_IMAGE", "python:3.11-slim")
        network = os.environ.get("CORECODER_DOCKER_NETWORK", "none")
        return DockerExecutor(image=image, network=network)
    return LocalExecutor()