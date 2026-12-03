#!/usr/bin/env python3
"""forge helper: work dir, per-stage diffs, gates, language packs, code graph and frozen tests.

Stage isolation uses the git index: after a stage is accepted its changes are staged,
so `git diff` (work tree vs index) shows only the stage in progress. Untracked files are
added with intent-to-add so they appear in diffs. Tool output dirs (.forge/, graphify-out/)
are excluded locally via .git/info/exclude and never touch the project's .gitignore.

`guard` is a PreToolUse hook: while tests are frozen it blocks Edit/Write on them.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

CONFIG = Path(".claude/forge.json")
LOCAL_CONFIG = Path(".claude/forge.local.json")
MAP = Path(".claude/project-map.md")
WORK_ROOT = Path(".forge")
FROZEN = WORK_ROOT / "frozen.txt"
GRAPH_DIR = "graphify-out"
INSTALLED_PLUGINS = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
FAIL_TAIL_LINES = 40
DEFAULT_GATE_TIMEOUT = 900
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # base for a repository without commits


def git(*args, check=True):
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode != 0:
        sys.exit(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def load_config():
    """forge.json (shared or personal) with forge.local.json (always personal) on top.

    Keys of the local file replace whole keys of the shared one: a local "gates" list replaces
    the shared list, it is not merged item by item.
    """
    config = {}
    for path in (CONFIG, LOCAL_CONFIG):
        if path.exists():
            try:
                config.update(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError as e:
                sys.exit(f"{path}: invalid JSON: {e}")
    return config


def exclude_locally(entry: str):
    exclude = Path(git("rev-parse", "--git-path", "info/exclude").strip())
    exclude.parent.mkdir(parents=True, exist_ok=True)
    lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.exists() else []
    if entry not in lines:
        with exclude.open("a", encoding="utf-8") as f:
            f.write(f"\n{entry}\n")


def update_graph():
    """Rebuild the code graph if the project uses one. Static parsing: no tokens spent."""
    if load_config().get("graph") != "graphify":
        return "graph off"
    if not shutil.which("graphify"):
        return "graph off (graphify not installed)"
    exclude_locally(GRAPH_DIR + "/")
    result = subprocess.run(["graphify", "update", ".", "--force"], capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        return f"graph update failed: {result.stderr.strip().splitlines()[-1:]}"
    return "graph updated"


def installed_plugin_names():
    try:
        plugins = json.loads(INSTALLED_PLUGINS.read_text(encoding="utf-8")).get("plugins", {})
    except (OSError, json.JSONDecodeError):
        return None
    return {key.split("@")[0] for key in plugins}


def missing_packs(config):
    """Pack plugins named in the config but not installed. None when that cannot be told."""
    installed = installed_plugin_names()
    if installed is None:
        return None
    plugins = {pack["skill"].split(":")[0] for pack in config.get("packs", []) if ":" in pack["skill"]}
    return sorted(plugins - installed)


def cmd_config(args):
    if not CONFIG.exists() and not LOCAL_CONFIG.exists():
        setup = "$forge:setup" if args.codex else "/forge:setup"
        print(f"VERDICT: NO_CONFIG run {setup}")
        sys.exit(1)
    config = load_config()
    print(json.dumps(config, ensure_ascii=False))
    missing = None if args.codex else missing_packs(config)
    if missing:
        print(f"NOTE: packs not installed: {', '.join(missing)} "
              "(ignore if loaded with --plugin-dir)", file=sys.stderr)


def cmd_exclude(args):
    """Keep files out of git for this clone only (.git/info/exclude), never in .gitignore."""
    git("rev-parse", "--is-inside-work-tree")
    for path in args.paths:
        exclude_locally(Path(path).as_posix())
    print(f"VERDICT: EXCLUDED {' '.join(args.paths)}")


def cmd_start(args):
    work = Path(args.work)
    git("rev-parse", "--is-inside-work-tree")
    exclude_locally(WORK_ROOT.as_posix() + "/")
    exclude_locally(LOCAL_CONFIG.as_posix())
    dirty = git("status", "--porcelain").strip()
    if dirty and not args.allow_dirty:
        print("VERDICT: DIRTY work tree has uncommitted changes:")
        print("\n".join(dirty.splitlines()[:10]))
        sys.exit(2)
    work.mkdir(parents=True, exist_ok=True)
    FROZEN.unlink(missing_ok=True)
    if args.base:
        base = git("rev-parse", "--verify", args.base).strip()
    else:
        base = git("rev-parse", "--verify", "--quiet", "HEAD", check=False).strip() or EMPTY_TREE
    (work / "base").write_text(base + "\n", encoding="utf-8")
    print(f"VERDICT: STARTED base={base[:12]} work={work} {update_graph()}, {map_status()}")


def cmd_diff(args):
    work = Path(args.work)
    git("add", "--intent-to-add", "--all", "--", ".")
    # Without a base, git diff compares the work tree with the index: the current stage only
    target = [(work / "base").read_text(encoding="utf-8").strip()] if args.all else []
    patch = git("diff", *target)
    stat = git("diff", "--shortstat", *target)
    Path(args.out).write_text(patch, encoding="utf-8")
    print(f"VERDICT: DIFF {args.out} {stat.strip() or 'no changes'}")


def cmd_accept(args):
    # Excluded dirs are never staged by --all
    git("add", "--all", "--", ".")
    print(f"VERDICT: ACCEPTED stage changes staged, {update_graph()}")


def cmd_graph(args):
    print(f"VERDICT: {update_graph()}")


def glob_regex(pattern: str):
    """Glob with `**` spanning directories: `crates/**`, `**/*.rs`, `app/src/**/*.vue`."""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern.strip("/"))
    tokens = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(tokens.get(part, re.escape(part)) for part in parts) + r"\Z")


def repo_relative(file: str):
    path = Path(file)
    if path.is_absolute():
        try:
            path = path.resolve().relative_to(Path.cwd().resolve())
        except ValueError:
            return path.as_posix()
    return path.as_posix().removeprefix("./")


def matching_packs(config, files):
    """Pack skills whose paths match any of the files; a pack without paths matches everything."""
    rel_files = [repo_relative(f) for f in files]
    skills = []
    for pack in config.get("packs", []):
        patterns = [glob_regex(p) for p in pack.get("paths", [])]
        if not files or not patterns or any(p.match(f) for p in patterns for f in rel_files):
            skills.append(pack["skill"])
    return skills


def cmd_packs(args):
    skills = matching_packs(load_config(), args.files)
    print(f"VERDICT: PACKS {' '.join(skills) if skills else 'none'}")


PATH_TOKEN = re.compile(r"(?<![\w/.:*-])([\w.*-]+(?:/[\w.*-]+)+/?)")
LEADING_SYMBOL = re.compile(r"^\s*(?:[-*]\s*)?`?([A-Za-z_][\w:]*)\s*[(`]")


def path_exists(token):
    return any(Path().glob(token.rstrip("/"))) if "*" in token else Path(token).exists()


def stale_map_lines():
    """Lines of the project map whose paths or helper names no longer exist.

    A token counts as a repo path only if its first segment is a top-level entry of the repo
    (case-sensitive), so prose like "DB/HTTP", other repositories and URLs are not checked.
    Globs (`src/config.*`) must match something. A line starting with `name(` and naming a file
    must find `name` in that file.
    """
    if not MAP.exists():
        return None, []
    top_level = set(os.listdir("."))
    stale = []
    for number, line in enumerate(MAP.read_text(encoding="utf-8").splitlines(), 1):
        paths = [p for p in PATH_TOKEN.findall(line) if p.split("/")[0] in top_level]
        missing = [p for p in paths if not path_exists(p)]
        if missing:
            stale.append(f"{number}: missing {', '.join(missing)}")
            continue
        symbol = LEADING_SYMBOL.match(line)
        files = [Path(p) for p in paths if "*" not in p and Path(p).is_file()]
        if symbol and files:
            name = symbol.group(1).split("::")[-1]
            word = re.compile(rf"\b{re.escape(name)}\b")
            if not any(word.search(f.read_text(encoding="utf-8", errors="replace")) for f in files):
                stale.append(f"{number}: {name} not found in {', '.join(map(str, files))}")
    return True, stale


def map_status():
    exists, stale = stale_map_lines()
    if not exists:
        return "map missing"
    return f"map stale {len(stale)} (SCRIPT map-check)" if stale else "map ok"


def cmd_map_check(args):
    exists, stale = stale_map_lines()
    if not exists:
        print(f"VERDICT: MAP MISSING {MAP} - run /forge:setup")
        return
    if not stale:
        print("VERDICT: MAP OK")
        return
    print(f"VERDICT: MAP STALE {len(stale)}")
    print("\n".join(stale))


def cmd_freeze(args):
    WORK_ROOT.mkdir(exist_ok=True)
    FROZEN.write_text("\n".join(Path(f).as_posix() for f in args.files) + "\n", encoding="utf-8")
    print(f"VERDICT: FROZEN {len(args.files)} test files")


def cmd_unfreeze(args):
    FROZEN.unlink(missing_ok=True)
    print("VERDICT: UNFROZEN")


def same_file(a: Path, b: Path):
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def cmd_guard(args):
    """PreToolUse hook. Exit 2 blocks the tool call and shows stderr to the model."""
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    cwd = Path(event.get("cwd") or ".").resolve()
    tool_input = event.get("tool_input", {})
    if event.get("tool_name") == "apply_patch":
        project = cwd
        while not (project / FROZEN).exists() and not (project / ".git").exists():
            if project == project.parent:
                return
            project = project.parent
        targets = re.findall(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
                             tool_input.get("command", "").replace("\r\n", "\n"), re.MULTILINE)
        paths = [cwd / target.strip() for target in targets]
    else:
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        paths = [project / target] if target else []
    frozen_list = project / FROZEN
    if not frozen_list.exists():
        return
    for line in frozen_list.read_text(encoding="utf-8").splitlines():
        if line.strip() and any(same_file(project / line.strip(), path) for path in paths):
            print(f"forge: {line.strip()} is frozen - tests are read-only while the stage is "
                  "implemented. If the test contradicts the spec, reply VERDICT: TEST_DISPUTE.",
                  file=sys.stderr)
            sys.exit(2)


def gate_command(config, run):
    """Gates are written in POSIX shell. On Windows shell=True would mean cmd.exe."""
    shell = config.get("shell") or shutil.which("bash")
    return ([shell, "-c", run], False) if shell else (run, True)


def run_gate(config, gate):
    timeout = gate.get("timeout", DEFAULT_GATE_TIMEOUT)
    command, use_shell = gate_command(config, gate["run"])
    try:
        result = subprocess.run(command, shell=use_shell, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
        return result.returncode == 0, result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout} s"


def cmd_gates(args):
    config = load_config()
    gates = config.get("gates", [])
    if args.only:
        gates = [gate for gate in gates if gate["name"] == args.only]
    if not gates:
        print(f"VERDICT: NO_GATES {'no gate named ' + args.only if args.only else 'configure gates'}"
              " in .claude/forge.json")
        sys.exit(1)
    for gate in gates:
        started = time.monotonic()
        ok, output = run_gate(config, gate)
        print(f"{'PASS' if ok else 'FAIL'} {gate['name']} ({time.monotonic() - started:.0f} s)")
        if not ok:
            print("\n".join(output.rstrip().splitlines()[-FAIL_TAIL_LINES:]))
            print(f"VERDICT: GATES FAILED at {gate['name']}")
            sys.exit(1)
    print("VERDICT: GATES PASSED")


def main():
    parser = argparse.ArgumentParser(prog="forge")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start")
    start.add_argument("--work", required=True)
    start.add_argument("--allow-dirty", action="store_true")
    start.add_argument("--base", help="revision the final diff starts from (default HEAD)")
    start.set_defaults(handler=cmd_start)

    diff = sub.add_parser("diff")
    diff.add_argument("--work", required=True)
    diff.add_argument("--all", action="store_true", help="everything since the base revision")
    diff.add_argument("out")
    diff.set_defaults(handler=cmd_diff)

    accept = sub.add_parser("accept")
    accept.add_argument("--work", required=True)
    accept.set_defaults(handler=cmd_accept)

    config = sub.add_parser("config", help="merged forge.json + forge.local.json")
    config.add_argument("--codex", action="store_true", help="resolve pack availability in the Codex session")
    config.set_defaults(handler=cmd_config)

    exclude = sub.add_parser("exclude", help="ignore paths in this clone only")
    exclude.add_argument("paths", nargs="+")
    exclude.set_defaults(handler=cmd_exclude)

    packs = sub.add_parser("packs", help="language pack skills for the given files")
    packs.add_argument("files", nargs="*")
    packs.set_defaults(handler=cmd_packs)

    sub.add_parser("graph").set_defaults(handler=cmd_graph)
    sub.add_parser("map-check", help="paths and helpers in the project map that no longer exist") \
        .set_defaults(handler=cmd_map_check)

    freeze = sub.add_parser("freeze", help="make test files read-only for Edit/Write")
    freeze.add_argument("files", nargs="+")
    freeze.set_defaults(handler=cmd_freeze)

    sub.add_parser("unfreeze").set_defaults(handler=cmd_unfreeze)
    sub.add_parser("guard", help="PreToolUse hook").set_defaults(handler=cmd_guard)

    gates = sub.add_parser("gates")
    gates.add_argument("--only", help="run a single gate by name")
    gates.set_defaults(handler=cmd_gates)

    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
