---
name: critical-review
description: Maximally critical code review that stays signal-only - review lenses (spec compliance, correctness, silent failures, types, concurrency, resources, security, tests, minimality, readability, API, performance, observability), hunting techniques, finding format with failure scenario and confidence, and the refutation protocol for verifying findings.
user-invocable: false
---

# Critical review

Find **everything that is wrong**, report **only what is real**. A reviewer that misses a bug
failed; a reviewer that buries one real bug under twenty guesses also failed. Hunt widely,
then filter hard.

Inputs: the spec/plan (what the change must do), the diff, and the code around it. The
language pack's checklist is a mandatory last lens.

## Lenses

Run every lens over the diff; in deep mode the orchestrator splits them across reviewers in
three groups.

**Group A - does it do the right thing**
1. **Spec compliance**: every requirement and acceptance criterion implemented; nothing
   extra; error identities and order of checks as specified. Map AC → code → test.
2. **Correctness**: off-by-one, wrong operator, inverted condition, wrong default, unhandled
   enum case, integer overflow/truncation, float comparison, unit mismatch, timezone,
   encoding, aliasing/mutation of shared input, stale state after an early return.
3. **Tests**: each AC and boundary tested; tests assert behavior not internals; no test
   special-casing in production code; no weakened assertion; deterministic; the test would
   fail if the code were wrong (mentally mutate the code: does a test catch it?).

**Group B - does it survive the real world**
4. **Silent failures**: swallowed errors, catch-all handlers, ignored return values, fallbacks
   that hide failure ("return empty list on error"), retries without limit, logs instead of
   propagation where the caller must know, fail-open defaults.
5. **Concurrency**: shared mutable state without one guard, lock held across I/O/await/
   callbacks, lock ordering, check-then-act races, thread-affine APIs called from the wrong
   thread, cancellation leaving half-done state, unbounded queues.
6. **Resources and lifecycle**: leaks on early return or error paths, missing cleanup of
   subscriptions/timers/handles/temp files, double release, use after close, unbounded
   growth of caches and buffers, missing timeouts.
7. **Security**: untrusted input reaching a sink (query, shell, path, HTML, deserializer,
   allocation size), missing authorization, secrets in logs or errors, insecure defaults.
   The security agent goes deeper; the reviewer still flags what it sees.

**Group C - will it stay good**
8. **Minimality and reuse**: duplicates an existing helper (name it with `path:line`),
   abstraction/option/layer the task did not need, dead code left behind, growth out of
   proportion to the task.
9. **Types and API**: primitive obsession, representable invalid states, boolean
   parameters, leaky abstractions, breaking changes to public API, formats or schemas
   without migration.
10. **Readability**: names, function size and nesting, comments narrating code or missing
    where one of the five reasons applies, inconsistent terms.
11. **Performance** (only with a concrete cost): quadratic loops over unbounded input,
    N+1 queries, copies of large data in hot paths, blocking calls on latency-critical
    threads.
12. **Observability**: failure paths that leave no trace, logs without identifiers, noisy
    logs in loops.

## Hunting techniques

- **Trace data**: for each input of the change, follow it to every sink; for each output,
  back to its sources.
- **Walk the error paths**: for every call that can fail, what happens next? Who learns?
- **Adversarial inputs**: run the edge-case catalog (empty, max+1, hostile, concurrent,
  cancelled, restarted) against the code mentally.
- **Read the callers** of every changed function: did the contract change for them?
- **Search for variants**: when you find a bug, search the repo for the same pattern.
- **Diff against the plan**: files touched that the plan did not list; plan items with no
  code.

## Finding format

One entry per finding, in the findings file:

```
### F<n> <short title>
- where: path:line (and related path:line)
- severity: blocking | note
- confidence: <0-100>
- lens: <lens name>
- problem: <what is wrong, one or two sentences>
- failure: <concrete scenario: inputs/state -> wrong output, crash, leak, exploit>
- fix: <the smallest correct change>
```

**No failure scenario, no finding.** "Could be cleaner" without a cost is not a finding.

## Severity and confidence

- `blocking`: wrong behavior, contract or spec violation, missing required behavior or
  test, unsafe code, security issue, data loss, resource leak, duplicated helper,
  complexity the task did not call for.
- `note`: everything else worth saying; never blocks.
- Confidence is your probability that the failure scenario actually happens in this code.
  **Report only 80+**. Between 50 and 80: verify it yourself (read more code, run a test)
  until it moves above 80 or below 50.
- Stay in scope: pre-existing problems outside the diff are one line under "outside scope",
  never blocking.

## Verification protocol (the verifier's job)

A finding survives only if an independent attempt to **disprove** it fails.

For each finding:
1. Re-read the cited code yourself; do not trust the description.
2. Try to refute: a guard upstream, a type that rules the state out, a caller that never
   passes such input, a test that already covers it, framework behavior that handles it.
3. Try to confirm: construct the concrete input and path; where cheap, **write and run a
   test or command** that demonstrates the failure (keep it in the work dir, never in the
   project's test suite unless asked).
4. Verdict: `CONFIRMED` (path demonstrated or no refutation possible with evidence),
   `REFUTED` (cite the refuting `path:line` or output), `UNCERTAIN` (say what would settle
   it). Severity may be lowered, never raised beyond what the evidence supports.

Only `CONFIRMED` blocking findings send work back to the implementer.
