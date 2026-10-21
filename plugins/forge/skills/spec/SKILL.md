---
name: spec
description: Turn a task from any source into a grilled, testable spec without writing code - intake, requirements with acceptance criteria, one critic round, the user's decisions. Run as /forge:spec <task|id|url|path> [--no-questions].
argument-hint: <task | tracker id | url | path> [--no-questions]
disable-model-invocation: true
---

# forge: spec

`SCRIPT` = `python "${CLAUDE_PLUGIN_ROOT}/scripts/forge.py"`. Methodology files:
`${CLAUDE_PLUGIN_ROOT}/skills/<name>/SKILL.md` - read them, do not invoke them.

1. `SCRIPT config` (`NO_CONFIG` is fine here: use defaults, no packs). `W` =
   `.forge/<YYYY-MM-DD>-<slug>`; `SCRIPT start --work W --allow-dirty` (nothing is built, a
   dirty tree does not matter).
2. **Intake**: read the intake methodology and write `W/task.md`.
3. Dispatch `forge:analyst` with `W`, `DOCS` → `W/spec.md`.
4. Its open questions → AskUserQuestion, one question each, recommended answer first marked
   "(Recommended)"; with `--no-questions` the recommended answers. Resume the analyst with the
   answers.
5. Dispatch `forge:critic` with `W/spec.md` and `W/task.md` (spec only, one round).
   `[defect]` → resume the analyst; `[decision]` → the user → the analyst.
6. Report: the path `W/spec.md`, requirement count, decisions taken, assumptions left, and
   the next command: `/forge:flow W/spec.md` (flow reads an existing spec instead of writing
   one).

Never write to the tracker. If the user asks to post the spec there, show the text first and
post only after an explicit yes.
