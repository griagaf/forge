---
name: tdd
description: Test-driven development and debugging - tests from acceptance criteria before code, red for the right reason, minimal green, refactor; behavior through public interfaces, boundaries, property tests, mocks only at system edges, regression test first for bugs, root-cause debugging.
user-invocable: false
---

# TDD

## The cycle

1. **Test list** from the spec: every acceptance criterion `input -> expected`, then what the
   criteria imply but omit (catalog below).
2. **Red**: write the tests through the public interface named in the plan; run them; confirm
   each fails **for the expected reason** (missing function, wrong value) - not a typo, an
   import error or a broken fixture. A compile failure because the interface does not exist
   yet counts as red.
3. **Green**: the smallest code that passes. No extra options, branches or generality the
   tests do not demand.
4. **Refactor** with the tests green: names, duplicates, structure. Re-run after each step.

Tests written after the code test what the code does, not what it should do. When the
workflow freezes tests, they are read-only during implementation: a test that contradicts the
spec is disputed, never edited, weakened, skipped or special-cased in production code.

## What to test

- **Behavior through the public interface**, never internals: a refactor that keeps behavior
  must keep the tests green.
- Per limit: at, below and above (±1); empty and maximum input; malformed input; each error
  path with its exact error identity; **order of checks** when several rules are violated.
- Idempotency, concurrency and cancellation where the spec mentions them.
- Invariants over many inputs ("decode(encode(x)) == x", "sorted output is a permutation of
  input", "never exceeds the limit") → **property-based tests** with the language's library.
- Parsers and decoders of untrusted input → also fuzz targets when the language pack has a
  fuzzing tool; the seed corpus comes from the edge cases.
- A contract with another component (schema, event order, protocol) → a contract test on the
  shared definition, not on a copy.

## How tests look

- One behavior per test; the name states the rule: `rejects_file_above_limit`, not
  `test_upload_3`. Arrange - act - assert, visible at a glance.
- Deterministic: no sleeps, real clocks, real network, shared global state or test order
  dependence. Inject time and randomness.
- **No mocks for pure logic.** Mock only at system boundaries (network, clock, OS, external
  service) and only when the real thing is slow, flaky or unavailable; prefer fakes (an
  in-memory implementation of the same interface) over call-recording mocks.
- Assert on outcomes (returned value, stored state, emitted event), not on which internal
  functions were called.
- Test data is minimal and explicit; builders or fixtures for noise, not for meaning.
- Unwrap/expect-style shortcuts are fine inside tests: a panic is a failed test.
- Coverage is a by-product, not a goal: an uncovered branch is a question ("is it needed?
  is it tested?"), not a reason to write an assertion-free test.

## Bugs: reproduction first

1. Write a test that reproduces the reported behavior; watch it fail.
2. Find the **root cause** (below), fix it there.
3. The test passes; run the whole suite; look for the same mistake elsewhere (variant search:
   same API misuse, same pattern) and add cases for them.

## Debugging: root cause, not symptom

1. **Observe**: exact error, inputs, environment, the first point where state is wrong.
2. **Hypothesize** one cause that explains *all* observations.
3. **Test the hypothesis** with the cheapest experiment (a log line, a test, a bisect,
   a debugger) - one variable at a time.
4. Confirmed → fix the cause; refuted → next hypothesis. Never stack speculative fixes.
5. Three failed hypotheses → stop and re-read the assumptions (the bug is in what you are
   sure about). A fix that grows the code by tens of lines usually treats a symptom.

## Done means evidence

Before claiming green: run the stage's tests **and** the full suite now, read the output,
count failures. A previous run, "should pass" or an agent's report are not evidence.
