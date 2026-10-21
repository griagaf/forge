---
name: requirements
description: Spec-driven development - turn a task into a testable spec with numbered requirements, acceptance criteria as input -> expected, non-functional requirements, an edge-case catalog, explicit open questions and traceability to tests and stages.
user-invocable: false
---

# Requirements: from task to testable spec

A spec states **what** and **why**, never **how**. Its test: every requirement can be checked
by a test or a command, and two engineers reading it would build the same behavior.

The project's standing rules (CLAUDE.md, docs from `.claude/forge.json`, contracts such as
OpenAPI files or schemas) are the constitution: a spec may not contradict them silently - a
conflict is an open question.

## Process

1. Read `task.md`, the project map, the docs and the code the task touches. Facts you can look
   up are never questions.
2. Restate the goal in two sentences: the user-visible change and why it matters.
3. Draw the scope line: in scope, out of scope (explicitly - this is where creep is stopped).
4. Write requirements, then acceptance criteria per requirement.
5. Walk the edge-case catalog and the non-functional checklist below; each hit becomes a
   requirement, a criterion or an explicit "not required".
6. Mark what only the user can decide as `[NEEDS CLARIFICATION: <question>; recommended:
   <answer>, because <reason>]`. Never guess product behavior silently.
7. Self-check against the quality rules; then hand off.

## Spec format (`spec.md`, at most ~120 lines)

```
# <title>
Source: <tracker ref or "user request">

## Goal
<two sentences>

## Scope
In: <bullets>.  Out: <bullets>.

## Requirements
R1 <one behavior, active voice, observable>.
   - AC1.1 <input/state> -> <expected output/state>
   - AC1.2 <boundary or error case> -> <expected>
R2 ...

## Non-functional
N1 Security: <trust boundary, validation, authz, secrets> -> <how verified>
N2 Performance/limits: <number with unit> -> <how verified>
N3 Compatibility: <platforms, versions, formats, migrations>
N4 Observability: <what is logged/measured; what must never be logged>

## Edge cases
<each with expected behavior, or "out of scope">

## Open questions
[NEEDS CLARIFICATION: ...]

## Assumptions
<made when nobody could answer; each one is a risk>
```

## Quality rules

- **One behavior per requirement**, numbered, stable ids (tests and stages refer to them).
- **Observable**: through a public interface, output, stored state, emitted event, exit code.
  "Internally uses a cache" is design, not a requirement.
- **Concrete values**: limits with units and inclusive/exclusive bounds ("at most 10 MiB
  inclusive"), formats with an example, error identities ("returns `TooLarge`"), order of
  checks when several fail.
- **No weasel words**: fast, robust, user-friendly, appropriate, etc., should, normally,
  usually - replace with a number or a rule, or drop.
- **Errors are behavior**: every failure the caller can observe has its own criterion.
- **Consistent terms**: one name per entity, matching the code and the domain glossary.

## Edge-case catalog

Walk every line; most produce at least one criterion:

| Area | Ask |
|---|---|
| size | empty, one, many, maximum, maximum + 1 |
| numbers | zero, negative, overflow, NaN/infinity, precision, units |
| text | empty, whitespace, unicode (combining, RTL, emoji), invalid encoding, very long |
| paths/files | missing, no permission, symlink, outside the allowed root, non-UTF-8 name, locked |
| time | timezones, DST, clock going back, leap, timeouts, slow peer |
| state | not initialized, already done (idempotency), concurrent modification, partial failure |
| identity | unknown id, deleted, duplicate, other user's (authorization) |
| environment | offline, platform not supported, feature disabled, low disk/memory |
| lifecycle | cancel mid-way, restart during operation, shutdown, upgrade with old data |
| input trust | malformed, hostile (injection, traversal, huge, deeply nested), replayed |

## Non-functional checklist

Security (trust boundaries, who may do this, what is validated, secrets, audit trail);
limits (sizes, rates, timeouts, memory); compatibility (platforms, API/format/version,
migration of existing data); reliability (retries, idempotency, partial failure);
observability (logs, metrics, what must never be logged); accessibility and i18n for UI.

## Traceability

The plan maps every `R`/`N` to at least one stage and one test; every acceptance criterion
becomes a test case `input -> expected`. A requirement without a test is either untestable
(rewrite it) or not required (move it out of scope). A test without a requirement is scope
creep or a missing requirement - ask.

## For a bug

The spec is: observed behavior, expected behavior, minimal reproduction, the scope of the fix
(which callers are affected), and the regression criterion "reproduction -> expected". The
first test written is the reproduction.
