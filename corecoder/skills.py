"""Lightweight skill system for reusable task instructions.

Skills are Markdown files with optional front matter that provide
task execution strategies (debug workflows, review checklists, etc.).
Skills are loaded on demand, not injected into the system prompt.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

_DEFAULT_PATHS = ["skills", ".corecoder/skills"]
_MAX_CHARS = 8000


@dataclass
class Skill:
    name: str
    description: str
    path: Path


def _parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Parse --- key: value --- front matter. Returns (meta, body)."""
    if not text.startswith("---\n"):
        return {}, text

    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text

    meta_block = text[4:end]
    body = text[end + 5:].lstrip("\n")

    meta: dict[str, str] = {}
    for line in meta_block.split("\n"):
        line = line.strip()
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()

    return meta, body


def parse_skill_file(path: Path) -> Skill:
    """Parse a skill file and return a Skill object."""
    text = path.read_text(encoding="utf-8")
    meta, _ = _parse_front_matter(text)

    name = meta.get("name") or path.stem
    description = meta.get("description", "")

    return Skill(name=name, description=description, path=path)


def discover_skills(paths: list[str] | None = None) -> list[Skill]:
    """Scan skill directories and return discovered skills.

    Deduplication: first found wins (skills/ before .corecoder/skills/).
    """
    if paths is None:
        paths = _DEFAULT_PATHS

    seen: set[str] = set()
    skills: list[Skill] = []

    for dir_path in paths:
        p = Path(dir_path)
        if not p.is_dir():
            continue

        for md_file in sorted(p.glob("*.md")):
            try:
                skill = parse_skill_file(md_file)
            except Exception:
                continue

            if skill.name not in seen:
                seen.add(skill.name)
                skills.append(skill)

    return skills


def load_skill(name: str, paths: list[str] | None = None) -> str:
    """Load a skill by name. Returns formatted skill content or error."""
    if ".." in name or "/" in name or "\\" in name:
        return f"Error: skill not found: {name}"

    skills = discover_skills(paths)
    skill = next((s for s in skills if s.name == name), None)

    if skill is None:
        return f"Error: skill not found: {name}"

    try:
        raw = skill.path.read_text(encoding="utf-8")
    except Exception:
        return f"Error: failed to load skill: {name}"

    _, body = _parse_front_matter(raw)

    header = f"Skill: {skill.name}"
    if skill.description:
        header += f"\nDescription: {skill.description}"

    content = f"{header}\n\n{body.strip()}"
    if len(content) > _MAX_CHARS:
        content = content[:_MAX_CHARS] + "\n\n... (truncated)"

    return content


def skills_summary(paths: list[str] | None = None) -> str:
    """Return name and description summary for system prompt."""
    skills = discover_skills(paths)
    if not skills:
        return ""

    lines = []
    for skill in skills:
        if skill.description:
            lines.append(f"- {skill.name}: {skill.description}")
        else:
            lines.append(f"- {skill.name}")
    return "\n".join(lines)