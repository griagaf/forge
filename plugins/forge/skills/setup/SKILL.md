---
name: setup
description: Prepare a project for forge - writes .claude/forge.json (language packs by path, task source, docs, gates, review depth, external auditors, code graph) and .claude/project-map.md (a short map every agent reads instead of re-exploring), shared with the team or kept personal. Run as /forge:setup [--refresh-map].
argument-hint: "[--refresh-map]"
disable-model-invocation: true
---

# forge: setup

`SCRIPT` = `python "${CLAUDE_PLUGIN_ROOT}/scripts/forge.py"`. If the files exist, show them and
ask what to change; `--refresh-map` rewrites only the map.

## 0. Who are the files for

Ask with AskUserQuestion before writing anything:

- **Only me** (recommended when the team has not agreed on forge): both files stay out of
  git for this clone - `SCRIPT exclude .claude/forge.json .claude/project-map.md` (writes
  `.git/info/exclude`, never `.gitignore`). Nothing reaches the team or a commit by accident.
- **The team**: both files are committed in a separate commit through the usual review.
  `forge.json` then holds only what works for everyone (gates CI runs, the shared task
  source); anything specific to this machine goes to `.claude/forge.local.json`.

`.claude/forge.local.json` is always personal: forge excludes it automatically. Its keys
replace whole keys of `forge.json`. Check the merged result with `SCRIPT config`.

## 1. `.claude/forge.json`

1. **Packs** - detect stacks and where they live (a monorepo has several):

   | Files | Pack skill | Typical paths |
   |---|---|---|
   | `Cargo.toml`, `*.rs` | `forge-rust:rust` | each crate dir, `src-tauri/**`, `xtask/**` |
   | `package.json` with `vue`, `*.vue` | `forge-vue:vue` | the frontend `src/**` |
   | `CMakeLists.txt`, `*.cpp`, `*.hpp` | `forge-cpp:cpp` | source dirs |

   Other stacks have no pack yet: leave them out; agents follow the project docs and the
   core methodologies there. A pack whose plugin is not installed → tell the user:
   `/plugin install forge-rust@forge`. Each entry: `{ "skill": "...", "paths": ["globs"] }`;
   `**` crosses directories, `*` does not; no `paths` = the whole repository.
2. **Task source** (`tasks.source`): ask where tasks come from, recommending what you detect -
   a connected Redmine/Kaiten/Jira/Linear MCP server, a GitHub/GitLab remote with `gh`/`glab`,
   a roadmap file (`docs/roadmap.md`, `ROADMAP.md`, `TODO.md`) → `"file:<path>"`, else `"text"`.
   Kaiten without MCP needs `KAITEN_TOKEN` and `KAITEN_DOMAIN` in the environment - never in
   the file.
3. **Docs**: paths of project rules agents must follow (`CLAUDE.md`, `CONTRIBUTING.md`,
   architecture, code style, test, contract docs, schemas). Paths only.
4. **Gates**: commands proving a change is done, in order (format, lint, build, tests,
   coverage, audit) - prefer exactly what CI or the project's task runner runs (`cargo xtask
   check`, `bun run check`, `make check`). One shell command each, non-zero exit on failure;
   they run in `bash -c` when bash is on PATH (Git Bash on Windows); `"shell": "<path>"`
   overrides. Each pack ships `forge.example.json` next to its SKILL.md with defaults. **Run
   each gate once** before writing it; a failing gate is reported, not written.
5. **Review**: `{"depth": "standard", "external": [...]}`. Depth `standard` (reviewer +
   security) is the default; `deep` adds lens groups, a verifier and external auditors; `none`
   only for prototypes. `external`: list the installed auditors among `claude-security`,
   `rust-review`, `c-review`, `insecure-defaults`, `supply-chain-risk-auditor` (check
   `claude plugin list`); suggest installing `claude-security` from the official marketplace
   and Trail of Bits skills (`/plugin marketplace add trailofbits/skills`) if none are.
6. **Graph**: if `graphify` is on PATH, set `"graph": "graphify"` and build it now with
   `graphify update .` (static parsing, no tokens; `graphify-out/` is excluded locally). Team
   mode: put `graph` in the local file - teammates may not have it.

```json
{
  "packs": [
    { "skill": "forge-rust:rust", "paths": ["crates/**", "app/src-tauri/**"] },
    { "skill": "forge-vue:vue", "paths": ["app/src/**"] }
  ],
  "tasks": { "source": "redmine" },
  "docs": ["CLAUDE.md", "docs/architecture.md"],
  "gates": [
    { "name": "rust", "run": "cargo xtask check", "timeout": 1800 },
    { "name": "ui", "run": "cd app && bun run check" }
  ],
  "review": { "depth": "standard", "external": ["claude-security"] },
  "graph": "graphify",
  "commitPerStage": false
}
```

## 2. `.claude/project-map.md`

At most 150 lines: what an engineer new to the repo needs before touching code, and nothing
the code says better. Use the graph (`graphify god-nodes`, `graphify explain`) and the docs;
read code only to confirm.

```
# <project> map
Purpose: <one line>. Stack: <languages, frameworks, build>.

## Layout
<dir or module> - <responsibility, one line>        (one line per module)

## Entry points
<file:line> - <what starts there: main, route table, command registry, CLI>

## Trust boundaries
<where untrusted data enters: HTTP, IPC commands, files, env, plugins> - <where validated>

## Reuse these (do not write a second one)
name(args) (<path>) - <what for, one line>          (errors, auth checks, config, DB access,
                                                      HTTP clients, OS wrappers, test helpers)
## Conventions
<rule> (<source doc>)                                (errors, naming, layering, tests, logging)

## Contracts
<what> - <where the source of truth lives>

## Build and test
<commands>
```

Write paths relative to the repo root and helpers as `name(args) (path)`: `SCRIPT map-check`
verifies both. Run it after writing - it must say `MAP OK`.

## 3. Confirm and finish

Show the files, ask the user to confirm, then write them (and run `SCRIPT exclude` for "only
me"). Team mode: suggest the commit `chore: forge - карта проекта и проверки` and do not
commit unless asked.

Upkeep is automatic: `/forge:flow` checks the map at start and edits the lines a task changed
as its last step. `--refresh-map` is only for drift tasks did not cause (manual refactors,
merges).
