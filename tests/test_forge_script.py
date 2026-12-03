import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins" / "forge" / "scripts" / "forge.py"


def run(repo, *args, stdin=None):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo, input=stdin,
                          capture_output=True, text=True, encoding="utf-8")


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / ".claude").mkdir()
    return tmp_path


def write_config(repo, config, name="forge.json"):
    (repo / ".claude" / name).write_text(json.dumps(config), encoding="utf-8")


def test_config_without_files_reports_no_config(repo):
    result = run(repo, "config")
    assert result.returncode == 1
    assert "NO_CONFIG" in result.stdout


def test_local_config_replaces_whole_keys(repo):
    write_config(repo, {"gates": [{"name": "a", "run": "true"}], "docs": ["README.md"]})
    write_config(repo, {"gates": [{"name": "b", "run": "true"}]}, "forge.local.json")
    config = json.loads(run(repo, "config").stdout)
    assert config == {"gates": [{"name": "b", "run": "true"}], "docs": ["README.md"]}


@pytest.mark.parametrize("files, expected", [
    (["crates/core/src/plan.rs"], "forge-rust:rust"),
    (["app/src/App.vue"], "forge-vue:vue"),
    (["crates/core/src/lib.rs", "app/src/main.ts"], "forge-rust:rust forge-vue:vue"),
    (["README.md"], "none"),
    ([], "forge-rust:rust forge-vue:vue"),
])
def test_packs_match_files_by_path(repo, files, expected):
    write_config(repo, {"packs": [
        {"skill": "forge-rust:rust", "paths": ["crates/**", "app/src-tauri/**"]},
        {"skill": "forge-vue:vue", "paths": ["app/src/**"]},
    ]})
    assert run(repo, "packs", *files).stdout.strip() == f"VERDICT: PACKS {expected}"


def test_double_star_prefix_matches_root_files_and_nested(repo):
    write_config(repo, {"packs": [{"skill": "x:rust", "paths": ["**/*.rs"]}]})
    assert "x:rust" in run(repo, "packs", "main.rs").stdout
    assert "x:rust" in run(repo, "packs", "a/b/c.rs").stdout
    assert "none" in run(repo, "packs", "a/b/c.rsx").stdout


def test_single_star_does_not_cross_directories(repo):
    write_config(repo, {"packs": [{"skill": "x:vue", "paths": ["src/*.vue"]}]})
    assert "x:vue" in run(repo, "packs", "src/App.vue").stdout
    assert "none" in run(repo, "packs", "src/deep/App.vue").stdout


def test_pack_without_paths_matches_everything(repo):
    write_config(repo, {"packs": [{"skill": "x:cpp"}]})
    assert "x:cpp" in run(repo, "packs", "anything/at/all.txt").stdout


def test_absolute_and_dot_paths_are_made_repo_relative(repo):
    write_config(repo, {"packs": [{"skill": "x:rust", "paths": ["crates/**"]}]})
    absolute = str(repo / "crates" / "a.rs")
    assert "x:rust" in run(repo, "packs", absolute).stdout
    assert "x:rust" in run(repo, "packs", "./crates/a.rs").stdout


def test_guard_blocks_frozen_file_and_allows_others(repo):
    run(repo, "freeze", "tests/plan.rs")
    event = {"cwd": str(repo), "tool_input": {"file_path": str(repo / "tests" / "plan.rs")}}
    blocked = run(repo, "guard", stdin=json.dumps(event))
    assert blocked.returncode == 2
    assert "frozen" in blocked.stderr
    event["tool_input"]["file_path"] = str(repo / "src" / "lib.rs")
    assert run(repo, "guard", stdin=json.dumps(event)).returncode == 0


@pytest.mark.parametrize("operation", ["Add File", "Update File", "Delete File", "Move to"])
def test_codex_patch_guard_checks_all_target_paths(repo, operation):
    child = repo / "tests"
    child.mkdir()
    run(repo, "freeze", "tests/frozen test.py")
    patch = ("*** Begin Patch\n*** Update File: editable.py\n"
             f"*** {operation}: frozen test.py\n*** End Patch")
    event = {"cwd": str(child), "tool_name": "apply_patch", "tool_input": {"command": patch}}
    assert run(repo, "guard", stdin=json.dumps(event)).returncode == 2
    event["tool_input"]["command"] = patch.replace("frozen test.py", "other.py")
    assert run(repo, "guard", stdin=json.dumps(event)).returncode == 0


def test_guard_is_silent_without_frozen_list_or_bad_input(repo):
    event = {"cwd": str(repo), "tool_input": {"file_path": "tests/plan.rs"}}
    assert run(repo, "guard", stdin=json.dumps(event)).returncode == 0
    assert run(repo, "guard", stdin="not json").returncode == 0


def test_unfreeze_lifts_the_block(repo):
    run(repo, "freeze", "tests/plan.rs")
    run(repo, "unfreeze")
    event = {"cwd": str(repo), "tool_input": {"file_path": "tests/plan.rs"}}
    assert run(repo, "guard", stdin=json.dumps(event)).returncode == 0


def test_gates_stop_at_first_failure(repo):
    write_config(repo, {"gates": [
        {"name": "ok", "run": "exit 0"},
        {"name": "bad", "run": "echo boom; exit 3"},
        {"name": "never", "run": "exit 0"},
    ]})
    result = run(repo, "gates")
    assert result.returncode == 1
    assert "PASS ok" in result.stdout
    assert "boom" in result.stdout
    assert "GATES FAILED at bad" in result.stdout
    assert "never" not in result.stdout


def test_gates_only_runs_one_named_gate(repo):
    write_config(repo, {"gates": [
        {"name": "bad", "run": "exit 1"},
        {"name": "ok", "run": "exit 0"},
    ]})
    result = run(repo, "gates", "--only", "ok")
    assert result.returncode == 0
    assert "bad" not in result.stdout
    missing = run(repo, "gates", "--only", "nope")
    assert missing.returncode == 1
    assert "no gate named nope" in missing.stdout


def test_start_refuses_dirty_tree_unless_allowed(repo):
    (repo / "a.txt").write_text("a", encoding="utf-8")
    assert run(repo, "start", "--work", ".forge/t").returncode == 2
    assert run(repo, "start", "--work", ".forge/t", "--allow-dirty").returncode == 0


def test_start_with_base_diffs_from_that_revision(repo):
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-qm", "one")
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    git(repo, "commit", "-qam", "two")
    assert run(repo, "start", "--work", ".forge/r", "--base", "HEAD~1").returncode == 0
    result = run(repo, "diff", "--work", ".forge/r", "--all", ".forge/r/final.diff")
    assert "1 file changed" in result.stdout
    assert "+two" in (repo / ".forge" / "r" / "final.diff").read_text(encoding="utf-8")


def test_stage_diff_shows_only_unaccepted_changes(repo):
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-qm", "init")
    run(repo, "start", "--work", ".forge/s")
    (repo / "b.txt").write_text("b\n", encoding="utf-8")
    run(repo, "accept", "--work", ".forge/s")
    (repo / "c.txt").write_text("c\n", encoding="utf-8")
    run(repo, "diff", "--work", ".forge/s", ".forge/s/stage.diff")
    stage = (repo / ".forge" / "s" / "stage.diff").read_text(encoding="utf-8")
    assert "c.txt" in stage and "b.txt" not in stage
    run(repo, "diff", "--work", ".forge/s", "--all", ".forge/s/all.diff")
    total = (repo / ".forge" / "s" / "all.diff").read_text(encoding="utf-8")
    assert "b.txt" in total and "c.txt" in total


def test_map_check_reports_missing_paths_and_helpers(repo):
    (repo / "src").mkdir()
    (repo / "src" / "util.rs").write_text("pub fn parse_plan() {}\n", encoding="utf-8")
    (repo / ".claude" / "project-map.md").write_text(
        "src/util.rs - helpers\n"
        "parse_plan(text) (src/util.rs) - parse\n"
        "render_plan(plan) (src/util.rs) - render\n"
        "src/gone.rs - removed\n", encoding="utf-8")
    result = run(repo, "map-check")
    assert "MAP STALE 2" in result.stdout
    assert "render_plan not found" in result.stdout
    assert "missing src/gone.rs" in result.stdout
