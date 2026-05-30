"""Command permission classification for bash tool.

Risk levels for shell command execution:
  Level 0 - read-only / inspect commands, always allowed
  Level 1 - low-risk commands, allowed by default
  Level 2 - medium-risk commands, requires confirmation (blocked for now)
  Level 3 - high-risk commands, permanently blocked
"""

import re
from dataclasses import dataclass


@dataclass
class PermissionResult:
    level: int
    action: str  # "allow" | "require_confirmation" | "block"
    reason: str


# Rules ordered by priority: Level 3 first, Level 0 last.
# First match wins.

_RULES: list[tuple[str, int, str]] = [
    # Level 3: high-risk, permanently blocked
    (r'rm\s+-rf', 3, "force recursive delete"),
    (r'rm\s+-r\b', 3, "recursive delete"),
    (r'\bdel\s+/[sfq]', 3, "force delete with flags"),
    (r'\brmdir\s+/[sq]', 3, "recursive directory removal"),
    (r'\bsudo\b', 3, "privilege escalation"),
    (r'\bchmod\s+(-[a-z]*r[a-z]*|--recursive)\b', 3, "recursive permission change"),
    (r'\bchown\s+(-[a-z]*r[a-z]*|--recursive)\b', 3, "recursive ownership change"),
    (r'\bmkfs\b', 3, "filesystem formatting"),
    (r'\bdd\s+.*of=/dev', 3, "direct device write"),
    (r'curl.+\|.+(?:bash|sh)', 3, "curl piped to shell"),
    (r'wget.+\|.+(?:bash|sh)', 3, "wget piped to shell"),
    (r'\bformat\b', 3, "disk formatting"),
    (r'\bdiskpart\b', 3, "disk partitioning"),
    # Level 2: medium-risk, requires confirmation
    (r'pip\s+install', 2, "package installation"),
    (r'pip\s+uninstall', 2, "package uninstallation"),
    (r'git\s+checkout', 2, "branch switch"),
    (r'git\s+switch', 2, "branch switch"),
    (r'git\s+reset\b', 2, "history modification"),
    (r'\bmv\s+', 2, "file move/rename"),
    (r'\bcp\s+', 2, "file copy"),
    (r'\bmove\s+', 2, "file move (Windows)"),
    (r'\bcopy\s+', 2, "file copy (Windows)"),
    (r'\bren\s+', 2, "file rename (Windows)"),
    # Level 1: low-risk, allowed
    (r'\bpytest\b', 1, "test runner"),
    (r'python.*-m\s+pytest', 1, "test runner"),
    (r'python\s+-m\s+\S+', 1, "Python module execution"),
    (r'python\s+\S+\.py', 1, "Python script execution"),
    (r'pip\s+show', 1, "package info query"),
    (r'pip\s+list', 1, "package list query"),
    (r'git\s+log', 1, "history query"),
    (r'git\s+branch', 1, "branch query"),
    (r'git\s+add', 1, "stage changes"),
    (r'git\s+commit', 1, "commit staged changes"),
    (r'git\s+push', 1, "push commits"),
    (r'git\s+pull', 1, "pull changes"),
    (r'git\s+fetch', 1, "fetch changes"),
    (r'git\s+stash', 1, "stash changes"),
    (r'git\s+merge', 1, "merge branches"),
    (r'git\s+rebase', 1, "rebase branches"),
    (r'git\s+remote', 1, "remote management"),
    (r'git\s+init', 1, "repo initialization"),
    (r'git\s+clean', 1, "clean working tree"),
    (r'git\s+describe', 1, "describe commit"),
    # Level 0: read-only, always allowed
    (r'\bpwd\b', 0, "print working directory"),
    (r'\bdir\b', 0, "directory listing (Windows)"),
    (r'\bls\b', 0, "directory listing"),
    (r'\bcat\s', 0, "file content display"),
    (r'\btype\s', 0, "file content display (Windows)"),
    (r'\bGet-Content\b', 0, "file content display (PowerShell)"),
    (r'git\s+status', 0, "repository status query"),
    (r'git\s+diff', 0, "difference query"),
    (r'\becho\b', 0, "text output"),
    (r'\bwhoami\b', 0, "user identity query"),
    (r'\bhostname\b', 0, "hostname query"),
    (r'\bwhich\s', 0, "command location query"),
    (r'\bwhere\s', 0, "command location query (Windows)"),
    (r'\bdate\b', 0, "date query"),
    (r'\btime\b', 0, "time query"),
    (r'\buname\b', 0, "system info query"),
    (r'\benv\b', 0, "environment variable query"),
]


def classify_command(command: str) -> PermissionResult:
    """Classify a shell command by risk level. Case-insensitive."""
    lower = command.lower().strip()

    for pattern, level, reason in _RULES:
        if re.search(pattern, lower):
            if level >= 3:
                return PermissionResult(level=level, action="block", reason=reason)
            elif level >= 2:
                return PermissionResult(
                    level=level, action="require_confirmation", reason=reason
                )
            else:
                return PermissionResult(level=level, action="allow", reason=reason)

    # Default: unknown commands are treated as Level 1 (low-risk, allow)
    return PermissionResult(level=1, action="allow", reason="unknown command")