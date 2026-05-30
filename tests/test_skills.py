"""Tests for skills module."""

from pathlib import Path

from corecoder.skills import (
    Skill,
    _parse_front_matter,
    parse_skill_file,
    discover_skills,
    load_skill,
    skills_summary,
)
from corecoder.tools.skill import LoadSkillTool


def _write_skill(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_parse_front_matter_with_meta():
    text = "---\nname: test-skill\ndescription: A test skill.\n---\n\n# Body\n\nContent."
    meta, body = _parse_front_matter(text)

    assert meta["name"] == "test-skill"
    assert meta["description"] == "A test skill."
    assert "# Body" in body
    assert "Content." in body


def test_parse_front_matter_without_meta():
    text = "# Just a heading\n\nNo front matter here."
    meta, body = _parse_front_matter(text)

    assert meta == {}
    assert body == text


def test_parse_skill_file_with_front_matter(tmp_path):
    path = tmp_path / "test-skill.md"
    _write_skill(path, "---\nname: test-skill\ndescription: A test skill.\n---\n\nBody content.")

    skill = parse_skill_file(path)
    assert skill.name == "test-skill"
    assert skill.description == "A test skill."
    assert skill.path == path


def test_parse_skill_file_without_front_matter(tmp_path):
    path = tmp_path / "no-meta.md"
    _write_skill(path, "# Title\n\nSome content without front matter.")

    skill = parse_skill_file(path)
    assert skill.name == "no-meta"
    assert skill.description == ""


def test_discover_skills_finds_md_files(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "alpha.md", "---\nname: alpha\ndescription: First.\n---\n\nAlpha body.")
    _write_skill(dir_a / "beta.md", "---\nname: beta\ndescription: Second.\n---\n\nBeta body.")

    skills = discover_skills(paths=[str(dir_a)])
    names = {s.name for s in skills}

    assert "alpha" in names
    assert "beta" in names
    assert len(skills) == 2


def test_discover_skills_deduplicates_by_name(tmp_path):
    dir_a = tmp_path / "skills"
    dir_b = tmp_path / ".corecoder" / "skills"

    _write_skill(dir_a / "shared.md", "---\nname: shared\ndescription: Project version.\n---\n\nProject.")
    _write_skill(dir_b / "shared.md", "---\nname: shared\ndescription: Runtime version.\n---\n\nRuntime.")

    skills = discover_skills(paths=[str(dir_a), str(dir_b)])

    assert len(skills) == 1
    assert skills[0].description == "Project version."


def test_load_skill_returns_content(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "demo.md", "---\nname: demo\ndescription: Demo skill.\n---\n\n# Body\n\nDemo content.")

    result = load_skill("demo", paths=[str(dir_a)])

    assert "Skill: demo" in result
    assert "Description: Demo skill." in result
    assert "# Body" in result
    assert "Demo content." in result
    # Should not contain raw front matter
    assert "---" not in result


def test_load_skill_not_found_returns_error(tmp_path):
    dir_a = tmp_path / "skills"

    result = load_skill("nonexistent", paths=[str(dir_a)])

    assert "Error: skill not found" in result


def test_load_skill_blocks_path_traversal():
    for name in ["../secret", "..\\secret", "/etc/passwd", "a/b", "a\\b"]:
        result = load_skill(name)
        assert "Error: skill not found" in result


def test_load_skill_truncates_long_content(tmp_path):
    dir_a = tmp_path / "skills"
    long_body = "x" * 9000
    _write_skill(dir_a / "big.md", f"---\nname: big\ndescription: Big.\n---\n\n{long_body}")

    result = load_skill("big", paths=[str(dir_a)])

    assert len(result) <= 8100  # 8000 + truncation notice
    assert "... (truncated)" in result


def test_skills_summary_only_has_name_description(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "alpha.md", "---\nname: alpha\ndescription: First.\n---\n\nLong body text that should not appear in summary.")

    summary = skills_summary(paths=[str(dir_a)])

    assert "alpha" in summary
    assert "First" in summary
    assert "Long body" not in summary


def test_load_skill_tool_returns_content(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "demo.md", "---\nname: demo\ndescription: Demo.\n---\n\n# Body\n\nContent.")

    tool = LoadSkillTool(paths=[str(dir_a)])
    result = tool.execute(name="demo")

    assert "Skill: demo" in result
    assert "Demo." in result
    assert "# Body" in result


def test_load_skill_tool_error_on_missing(tmp_path):
    dir_a = tmp_path / "skills"
    tool = LoadSkillTool(paths=[str(dir_a)])

    result = tool.execute(name="missing")

    assert "Error: skill not found" in result


def test_skill_discover_handles_empty_dir(tmp_path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    skills = discover_skills(paths=[str(empty_dir)])

    assert skills == []


def test_discover_skills_skips_bad_files(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "good.md", "---\nname: good\ndescription: Works.\n---\n\nBody.")
    # Write a file with invalid unicode
    bad_path = dir_a / "bad.md"
    bad_path.write_bytes(b"\xff\xfe\x00\x00")

    skills = discover_skills(paths=[str(dir_a)])

    names = {s.name for s in skills}
    assert "good" in names
    # bad.md should be skipped, not crash


def test_skills_summary_handles_no_skills(tmp_path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    summary = skills_summary(paths=[str(empty_dir)])

    assert summary == ""


def test_load_skill_returns_formatted_output(tmp_path):
    dir_a = tmp_path / "skills"
    _write_skill(dir_a / "fmt.md", "---\nname: fmt\ndescription: Test skill.\n---\n\nStep 1. Do this.\nStep 2. Do that.")

    result = load_skill("fmt", paths=[str(dir_a)])

    assert result.startswith("Skill: fmt\nDescription: Test skill.")
    assert "Step 1. Do this." in result
    assert "---" not in result


def test_load_skill_tool_with_default_paths():
    """LoadSkillTool without explicit paths should use defaults."""
    tool = LoadSkillTool()
    result = tool.execute(name="nonexistent-skill-name-xyz")

    assert "Error: skill not found" in result