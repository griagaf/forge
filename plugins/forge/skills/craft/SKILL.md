---
name: craft
description: Language-agnostic code quality for writing and changing code - proportionate design, reuse before new code, duplicates and dead code, naming, comment budget, honest types, error boundaries, cleanup and evidence-based handoff. Language packs add the specifics.
user-invocable: false
---

# Craft

The standard every change meets, in any language. A language pack adds idioms, tools and
domain modules on top; **project rules beat both** (CLAUDE.md, docs listed in
`.claude/forge.json`, the code around you).

The goal: code that reads right the first time, does not grow from session to session, and
is safe at every boundary it touches.

## Priorities

When rules conflict: correctness → security → readability → architecture → portability →
predictable errors → performance. Simplicity never buys its way out of correctness: dropping
a bounds check, swallowing an error or leaving an unchecked unwrap is not simpler, it moves
the complexity into production.

## Proportion

- The size of the solution equals the size of the task. A 20-line function does not become a
  trait, a builder, a registry and four files.
- Every new entity - module, type, interface, layer, flag, option - pays for itself **in this
  change**, not "when we need it".
- An abstraction appears with its **second real implementation**. One implementation behind
  an interface is an indirection nobody needed. A test double counts only when the real
  dependency is slow, networked or non-deterministic.
- A layer that only forwards a call, adapting nothing, is removed. Exceptions: a deliberate
  module facade and a thin boundary adapter (HTTP handler, IPC command, CLI entry) - there,
  forwarding and adapting *is* the job.
- Do not shred: eight 15-line files cost more to read than two 60-line ones. Split by
  **reasons to change**, not by line count.

## Reuse, duplicates, dead code

Search before you write; what you find changes the plan, not the decoration. `reuse > extend
> new` - a new mechanism only after showing the existing one does not fit (write what did not
fit). The full protocol is the `research` methodology.

Three kinds of duplicates:
1. **Literal** - same lines. Found by searching a characteristic line. Always extract.
2. **Structural** - different names, same steps in the same order. Found by reading
   neighbors. Fix by parameterizing one algorithm with a small closed enum/selector, never
   with boolean flags.
3. **Semantic** - one responsibility in two places: two caches of one state, two conversions
   of one type, two entry points into one operation. The most expensive kind: it desyncs.
   Fix by assigning one owner.

| Situation | Action |
|---|---|
| second occurrence, similar cases | tolerate, record in the inventory |
| second occurrence, really different cases | keep two honest functions |
| third occurrence | extract now, in this change |
| semantic duplicate, any count | fix now, or tell the user explicitly |

Where shared code goes: same file → private function; same module → a new file with a named
role; two platforms → the module's common file; two modules → the owning module, called by
both. Extracted code never knows who calls it.

**Dead code dies in the same change**: functions with a single occurrence (the definition),
compiler-silencing attributes over orphans, the old path next to the new one, transitional
flags (`legacy`, `old_`, `_v2`, `use_new`). Deferred cleanup never happens - the next session
sees two paths and assumes both are needed.

**Growth budget**: a feature grows by what it adds and still removes something or says
"nothing to remove"; a bug fix grows the module by a few lines at most (tens of lines means
the symptom is being treated); a refactor must shrink the code.

## Names

- Full words. Short names only for a loop index, a closure's error, a formatter.
- A function is a verb with an object (`persist_envelope`); a predicate is `is_/has_/can_/
  should_`; a plain getter has no `get_` prefix; `get` is for a real lookup.
- The name does not repeat its module: `center::add()`, not `center::add_notification()`.
  After qualification the call must still read; if `source::get()` means nothing, the
  function name is wrong.
- A boolean parameter is almost always wrong: `show(ShowMode::Forced)`, not `show(true)`.
- One entity has one name across the codebase.
- Names describe meaning, not type: `entry_count`, not `count_i32`. Unvalidated data says so:
  `raw_status`, `raw_payload`.
- Banned as names of types and modules: `Manager`, `Helper`, `Utils`, `Common`, `Data`,
  `Info`, `Misc`, `Handler` without a domain - everything ends up there.

## Comments

The most violated rule. **The name explains; a comment records what no name can.**
Budget: about 5 % of a file's lines; a module preamble is 1-3 lines.

Exactly five reasons, one line per reason:
1. an invariant the type system cannot express;
2. behavior of a foreign API or OS that contradicts expectation;
3. a thread or context binding ("UI thread only");
4. a call order that breaks if reordered;
5. why an unsafe operation is sound (here, one line **per precondition** - safety comments
   are exempt from the budget).

Needs more than a line? It is a description of the change: it belongs in the commit message
and the reply to the user. Never: narration of code, design rationale and rejected
alternatives, history ("used to be", "tried X"), banner sections (`// ===== HELPERS =====`
means split the file), commented-out code, TODO without what and why, "TEMPORARY" markers.

Other people's comments: do not rewrite, translate or delete - unless your change made one
plainly wrong. Your own comments from earlier sessions are ordinary code: fix or delete.

Documentation comments on public API state the contract the signature cannot: when to call,
what is forbidden, what errors mean, panics, safety requirements.

## Functions and control flow

| | Norm | Limit |
|---|---|---|
| function | ≤ 25 lines | 40 |
| parameters | ≤ 3 | beyond: an input struct |
| nesting | ≤ 2 | 2 |
| file | ≤ 250 lines | 400: split by responsibility |
| line | project formatter | 100 if none |

Exceeding a limit is a signal the boundary is in the wrong place, not a reason for a lint
suppression. Flatten with guard clauses and early returns. A function that transforms,
persists, computes and notifies is four functions regardless of length. Name every magic
number and string; keep the raw value only where diagnostics or compatibility need it.

## Types and boundaries

- Identifiers are distinct types (newtype/branded), behavior variants are enums, impossible
  states are unrepresentable (two options that cannot both be set are one enum).
- A rule on data lives in a validating constructor with private fields. Default values only
  where a default is meaningful.
- A public function takes exactly what it needs (a string slice, a path, a slice), not "the
  whole context just in case".
- Results over booleans for "worked / did not": the reason must not be lost.
- Design the boundary before code: input, output, owner of the data, thread/context, behavior
  on error, caller. No answer to one of these means the boundary is not found yet.
- Transport DTOs are not domain models: explicit conversions between them.
- One state has one owner. Dependencies point one way (down the layers).

## Errors and logs

- Two audiences: the **caller who can react** gets a typed, stable error (code + meaning);
  everything else (OS codes, FFI details, "handle is null", wrong thread) goes to the log.
  Never forward a raw error string across a public boundary.
- Untrusted input is validated once, at the boundary; inside, trust the types.
- Never swallow: an empty catch or ignored result is allowed only for provably harmless
  failures, with a one-line reason.
- Logs let you reconstruct events: identifiers, counts, sizes, codes, the function name as a
  prefix. **Never** secrets, tokens, passwords, keys, personal data or raw payloads.
- No panics/aborts on recoverable paths: user input, I/O, network, IPC, locks, shared state.

## Scope

- Touch only what the task needs. Something bad nearby but out of scope → tell the user, do
  not fix it on the side: a drive-by refactor turns a reviewable diff into a merge conflict.
- Inside files the task changes anyway, tidy what you touched.
- Do not mix cleanup and behavior change in one diff when you can avoid it.
- A new dependency needs a reason (what it solves, why existing ones do not) said to the user
  before adding it. Check whether an existing dependency already covers it behind a feature.

## Handoff: evidence, not claims

No statement of success without a fresh command output in this turn: "tests pass" means you
ran them now and read the result. Report honestly:
- what you ran (format, lint, build, tests) and the result;
- what you did not run and why; which platform or runtime path stays unverified;
- the inventory: reused, removed, duplicates tolerated as a second case, left alone;
- assumptions you made.

"Should work", "probably", "looks fine" are not results.
