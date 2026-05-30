"""Workspace-level sandbox for file and command access control.

Limits built-in tools to workspace root and blocks access to
protected files (.env, SSH keys, certificates). This is a
minimum workspace boundary, not a Docker/VM-level sandbox.
"""

import os
import re
from pathlib import Path


class SandboxError(Exception):
    """Path or command violates sandbox policy."""


# File names and patterns that are always protected
_PROTECTED_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
}

_PROTECTED_SUFFIXES = (".pem", ".key")

# Patterns for bash command violations
_BASH_VIOLATION_PATTERNS = [
    (r'\bcd\s+\.\.(?:\s|$|[/\\])', "cd to parent directory"),
    (r'\bcd\s+~', "cd to home directory"),
    (r'\bcd\s+\$HOME', "cd to $HOME"),
    (r'\bcd\s+%USERPROFILE%', "cd to %USERPROFILE%"),
    (r'~/.ssh', "access to ~/.ssh"),
    (r'\$HOME/', "access to $HOME"),
    (r'%USERPROFILE%[/\\]', "access to %USERPROFILE%"),
    (r'/etc/', "access to /etc/"),
    (r'C:\\Windows', "access to C:\\Windows"),
    (r'C:\\Users\\', "access to C:\\Users\\"),
]


def sandbox_enabled() -> bool:
    """Check if workspace sandbox is active."""
    return os.environ.get("CORECODER_SANDBOX", "workspace").lower() != "off"


def workspace_root() -> Path:
    """Return the workspace root directory."""
    root = os.environ.get("CORECODER_WORKSPACE_ROOT")
    if root:
        return Path(root).resolve()
    return Path.cwd()


def resolve_workspace_path(path: str | Path) -> Path:
    """Resolve a path relative to workspace root."""
    root = workspace_root()
    p = Path(path)
    if not p.is_absolute():
        p = root / p
    return p.resolve()


def is_protected_path(path: Path) -> bool:
    """Check if a path refers to a protected file.

    Protected: .env, .env.* (except .env.example), SSH keys, *.pem, *.key.
    """
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        return True

    name = resolved.name

    if name == ".env.example":
        return False

    if name == ".env" or name.startswith(".env."):
        return True

    if name in _PROTECTED_NAMES:
        return True

    if name.endswith(_PROTECTED_SUFFIXES):
        return True

    return False


def ensure_workspace_path(path: str | Path) -> Path:
    """Validate path is within workspace and not protected.

    Returns resolved Path or raises SandboxError.
    """
    if not sandbox_enabled():
        return resolve_workspace_path(path)

    root = workspace_root()
    resolved = resolve_workspace_path(path)

    try:
        resolved.relative_to(root)
    except ValueError:
        raise SandboxError("path outside workspace")

    if is_protected_path(resolved):
        raise SandboxError("protected path")

    return resolved


def validate_bash_command(command: str, cwd: str | Path | None = None) -> tuple[bool, str]:
    """Check bash command for sandbox violations.

    Returns (is_safe, reason). Conservative: blocks on pattern match.
    """
    if not sandbox_enabled():
        return True, ""

    ws_root = workspace_root()

    for pattern, reason in _BASH_VIOLATION_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            return False, reason

    if cwd:
        try:
            cwd_path = Path(cwd).resolve()
            cwd_path.relative_to(ws_root)
        except ValueError:
            return False, "cwd outside workspace"

    return True, ""


def cwd_within_workspace(cwd: str) -> bool:
    """Check if a cwd is within workspace root."""
    if not sandbox_enabled():
        return True
    try:
        Path(cwd).resolve().relative_to(workspace_root())
        return True
    except ValueError:
        return False