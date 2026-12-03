# Running Forge in Codex

Resolve the installed Forge root from this file's parent directory (`codex/..`).
In the workflow, substitute that absolute path for `${CLAUDE_PLUGIN_ROOT}`.
Run the quoted Python helper from the target project's root. For `SCRIPT config`
use `config --codex`. Forge shares its config, project map and work directories
with Claude Code. Include applicable `AGENTS.md` files among the project's rules.

Use the installed Forge skills in the Codex skill picker for references such as
`/forge:spec`. Match `PACKS` against the skills available in this session and
read their SKILL.md and routed modules by path. For a missing Forge pack, suggest
`codex plugin add <pack>@forge`. Check external auditors against the available
Codex skills. Run only auditors available in the current environment.

For a workflow role named `forge:<role>`, read `agents/<role>.md` under the Forge
root and each methodology listed in its frontmatter under `skills/<name>/SKILL.md`.
When delegating, give the worker these absolute paths and the workflow's inputs
and output paths. Use the available Codex agent and follow-up tools and session
model settings. When delegation is unavailable or disallowed, perform the role
passes sequentially and disclose that the review used one context. Use the
session's question mechanism for decisions. Follow the active permissions for
file, shell, tracker and network operations.

Keep frozen files read-only throughout implementation. The trusted Codex hook
checks edits through `apply_patch`. Use the workflow's test-dispute procedure
for any change to a frozen file.
