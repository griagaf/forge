---
name: audit
description: Security audit of changes or of a part of the codebase - threat model, vulnerability classes from sources to sinks with the language packs' security modules, refutation of every candidate, optional external auditors. Run as /forge:audit [working | <rev-range> | pr:<n> | path...] [--deep].
argument-hint: "[working | <rev>..<rev> | pr:<n> | <path>...] [--deep]"
disable-model-invocation: true
---

# forge: audit

`SCRIPT` = `python "${CLAUDE_PLUGIN_ROOT}/scripts/forge.py"`.

1. `W` = `.forge/<YYYY-MM-DD>-audit-<slug>`; `SCRIPT start --work W --allow-dirty` (creates `W`,
   excludes `.forge/` from git locally).
2. **Target**:
   - a change (`working`, a revision range, `pr:<n>`): build `W/final.diff` exactly as
     `/forge:review` does; the audit covers what the change introduces or makes reachable;
   - paths: the scope is those paths (default: the whole repository minus vendored,
     generated and test code - list what was set aside and why).
3. `PACKS` = `SCRIPT packs <files in the diff or the scope>`.
4. Dispatch `forge:security` with `W`, `PACKS`, `DOCS`, the target, findings file
   `W/security-1.md`. A large scope (many modules): split it by entry points or top-level
   modules into up to 4 parallel `forge:security` agents in one message, files
   `W/security-<part>-1.md`, each with the threat model's shared assumptions.
5. `--deep`: `forge:verifier` over all security findings → `W/verified-1.md`; then the
   external auditors from `review.external` that are installed (`claude-security`,
   Trail of Bits `rust-review`, `insecure-defaults`, `supply-chain-risk-auditor`), asking the
   user first if one states a time or token cost; their reports go to the verifier (resume).
6. Report: the threat model in 5 lines; confirmed findings by severity with the
   `entry -> sink` path and the fix; uncertain ones with what would settle them; counts of
   refuted candidates; what was examined and what was set aside; which auditors ran.

The audit changes nothing. Fixes are a separate request (`/forge:flow` with the findings file
as the task, or a direct edit the user asks for). A committed secret is reported as
"rotate", never just "delete".
