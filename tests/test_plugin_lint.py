import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
CORE = PLUGINS / "forge"
COMMANDS = {"flow", "spec", "review", "audit", "setup"}
METHODOLOGIES = {"craft", "research", "requirements", "tdd", "critical-review", "security", "intake"}
MAX_DESCRIPTION = 1536
MAX_SKILL_LINES = 500
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
PLUGIN_FILE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./{},-]+)")


def frontmatter(path: Path):
    """Minimal YAML subset used by skills and agents: `key: value` and `key:` + `  - item`."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path}: no frontmatter"
    block = text.split("---\n", 2)[1]
    meta, key = {}, None
    for line in block.splitlines():
        if line.startswith("  - "):
            meta[key].append(line[4:].strip().strip('"'))
        elif ":" in line:
            key, value = line.split(":", 1)
            meta[key] = value.strip().strip('"') or []
    return meta


def skill_files():
    return sorted(PLUGINS.glob("*/skills/*/SKILL.md"))


def agent_files():
    return sorted(PLUGINS.glob("*/agents/*.md"))


def markdown_files():
    return sorted(PLUGINS.rglob("*.md"))


def expand_braces(path: str):
    match = re.search(r"\{([^}]*)\}", path)
    if not match:
        return [path]
    return [p for option in match.group(1).split(",")
            for p in expand_braces(path[:match.start()] + option + path[match.end():])]


@pytest.mark.parametrize("path", skill_files() + agent_files(), ids=lambda p: str(p.relative_to(PLUGINS)))
def test_frontmatter_has_name_and_short_description(path):
    meta = frontmatter(path)
    assert meta.get("name"), "missing name"
    assert ":" not in meta["name"], "name must not contain ':'"
    assert meta.get("description"), "missing description"
    assert len(meta["description"]) <= MAX_DESCRIPTION


@pytest.mark.parametrize("path", skill_files(), ids=lambda p: str(p.relative_to(PLUGINS)))
def test_skill_name_matches_directory_and_size(path):
    assert frontmatter(path)["name"] == path.parent.name
    assert len(path.read_text(encoding="utf-8").splitlines()) <= MAX_SKILL_LINES


def test_core_has_every_command_and_methodology():
    names = {p.name for p in (CORE / "skills").iterdir() if (p / "SKILL.md").exists()}
    assert names == COMMANDS | METHODOLOGIES


@pytest.mark.parametrize("name", sorted(COMMANDS))
def test_commands_are_user_only(name):
    meta = frontmatter(CORE / "skills" / name / "SKILL.md")
    assert meta.get("disable-model-invocation") == "true"
    assert meta.get("argument-hint"), "commands document their arguments"


@pytest.mark.parametrize("name", sorted(METHODOLOGIES))
def test_methodologies_are_preloadable_and_hidden(name):
    meta = frontmatter(CORE / "skills" / name / "SKILL.md")
    assert meta.get("user-invocable") == "false"
    assert "disable-model-invocation" not in meta, "it would block preloading into agents"


@pytest.mark.parametrize("path", agent_files(), ids=lambda p: p.stem)
def test_agent_preloads_existing_core_methodologies(path):
    skills = frontmatter(path).get("skills", [])
    assert skills, "every forge agent preloads at least one methodology"
    for skill in skills:
        plugin, _, name = skill.partition(":")
        assert plugin == "forge" and name in METHODOLOGIES, skill


@pytest.mark.parametrize("path", agent_files(), ids=lambda p: p.stem)
def test_agent_has_model_and_tools(path):
    meta = frontmatter(path)
    assert meta.get("model") in {"opus", "sonnet", "haiku", "inherit"}
    assert meta.get("tools")


@pytest.mark.parametrize("path", markdown_files(), ids=lambda p: str(p.relative_to(PLUGINS)))
def test_relative_links_resolve(path):
    text = path.read_text(encoding="utf-8")
    for target in LINK.findall(text):
        if "://" in target or target.startswith("/"):
            continue
        assert (path.parent / target).exists(), f"broken link {target}"


@pytest.mark.parametrize("path", markdown_files(), ids=lambda p: str(p.relative_to(PLUGINS)))
def test_plugin_root_references_exist(path):
    plugin_root = path.relative_to(PLUGINS).parts[0]
    for reference in PLUGIN_FILE.findall(path.read_text(encoding="utf-8")):
        for target in expand_braces(reference.rstrip(".,")):
            if "<" in target:
                continue
            assert (PLUGINS / plugin_root / target).exists(), f"missing {target}"


@pytest.mark.parametrize("skill_dir", sorted(p.parent for p in PLUGINS.glob("forge-*/skills/*/SKILL.md")),
                         ids=lambda p: p.parent.parent.name)
def test_every_pack_module_is_routed_from_skill_md(skill_dir):
    skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    for module in skill_dir.glob("*.md"):
        if module.name != "SKILL.md":
            assert f"]({module.name})" in skill, f"{module.name} is not referenced from SKILL.md"
    assert (skill_dir / "forge.example.json").exists()
    json.loads((skill_dir / "forge.example.json").read_text(encoding="utf-8"))


def test_marketplace_matches_plugin_manifests():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    listed = {entry["name"]: entry for entry in market["plugins"]}
    on_disk = {p.name for p in PLUGINS.iterdir() if (p / ".claude-plugin" / "plugin.json").exists()}
    assert set(listed) == on_disk
    for name, entry in listed.items():
        manifest = json.loads((ROOT / entry["source"] / ".claude-plugin" / "plugin.json")
                              .read_text(encoding="utf-8"))
        assert manifest["name"] == name
        assert manifest["version"] == entry["version"]
        if name != "forge":
            assert manifest.get("dependencies") == ["forge"]


def test_pack_example_skills_point_to_their_own_pack():
    for example in PLUGINS.glob("forge-*/skills/*/forge.example.json"):
        plugin, skill = example.parts[-4], example.parent.name
        packs = json.loads(example.read_text(encoding="utf-8"))["packs"]
        assert [p["skill"] for p in packs] == [f"{plugin}:{skill}"]


def test_hook_points_to_existing_script():
    hooks = json.loads((CORE / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    command = hooks["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/forge.py" in command
    assert (CORE / "scripts" / "forge.py").exists()
