"""Load a named skill from the skills directory."""

from .base import Tool
from ..skills import load_skill


class LoadSkillTool(Tool):
    name = "load_skill"
    description = (
        "Load a skill by name. Returns the skill instructions. "
        "Use this when a task matches a known skill (e.g., debugging, code review, refactoring). "
        "Pass only the skill name, not a file path."
    )
    parameters = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Name of the skill to load (e.g., python-debug, code-review)",
            },
        },
        "required": ["name"],
    }

    def __init__(self, paths: list[str] | None = None):
        self.paths = paths

    def execute(self, name: str) -> str:
        return load_skill(name, paths=self.paths)