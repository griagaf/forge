---
name: cpp
description: C++ standard for writing and reviewing code - minimal design, ownership and RAII, safe APIs, errors, concurrency, security, tests, and the anti-patterns AI agents typically produce. Use when writing, changing or reviewing C++ code.
paths:
  - "**/*.cpp"
  - "**/*.cc"
  - "**/*.hpp"
  - "**/*.h"
  - "**/CMakeLists.txt"
---

# C++

**Project rules win.** If the project has CLAUDE.md, a code guide or docs listed in
`.claude/forge.json`, follow them where they differ from this skill. Match the code around
you: naming, error handling, file layout, comment density. The language-agnostic base is the
forge `craft` methodology (research first, proportion, reuse, comment budget, handoff).

| Module | Read when |
|---|---|
| [security.md](security.md) | untrusted input, parsing, buffers, processes, files, crypto, new dependencies; always in review |
| [checklist.md](checklist.md) | reviewing |

## Design: the smallest thing that works

- Free functions over classes. A class exists to protect an **invariant** or own a
  **resource**; plain data is a `struct` with public fields.
- An interface (abstract base, template parameter, `std::function` slot) needs **two real
  implementations now** - a test double counts only when the real dependency is slow,
  networked or non-deterministic.
- Reuse first: grep for an existing helper before writing one. Extend it if it almost fits.
- Split a function when it does two things you can name, not to hit a line count. A function
  that checks, detects, formats and builds the result is four functions.
- Name constants and signatures: `constexpr std::size_t kMaxImageBytes = 10 * kMiB;`,
  `std::string_view kPngSignature = "\x89PNG\r\n\x1a\n";` - never bare numbers or byte lists
  whose meaning lives only in a comment.

## Ownership and lifetime (RAII)

- Every resource is owned by an object whose destructor releases it. No naked `new`/`delete`,
  `malloc`/`free`, manual `close`/`unlock` on a path that can throw or return early.
- `std::unique_ptr` by default; `std::shared_ptr` only for genuinely shared ownership (state
  why). Raw pointers and references are non-owning.
- Rule of zero: let members manage themselves. If you write one of destructor/copy/move,
  justify all five.
- `std::string_view` and `std::span` are non-owning: never return one that points into a
  temporary or a local; never store one beyond the owner's lifetime.
- Coroutines and async callbacks: take parameters **by value**; never capture references or
  `this` into a callback that can outlive the caller.

## Types and APIs

- `enum class`, `constexpr`, `const` by default, `[[nodiscard]]` on results that must not be
  ignored.
- Pass cheap types by value, large read-only ones by `const&`, sinks by value + `std::move`.
- `std::size_t` for sizes and indices; do not mix signed and unsigned in comparisons.
- `std::optional` for "maybe absent", `std::variant`/`std::expected` for "result or error" -
  in the style the project already uses.
- Headers: include what you use, no `using namespace` at file scope, internal helpers in an
  anonymous namespace in the `.cpp`.

## Errors

- Choose by the project's convention; within it: exceptions for broken invariants and
  unreachable resources, return values for expected failures (validation, not found).
- Never swallow: no empty `catch`, no `catch (...)` without rethrow or a logged, deliberate
  fallback.
- Validate at the boundary (input from network, files, users) once; inside, trust types.
- Error messages to users carry no internals; logs carry context, never secrets.

## Concurrency

- Shared mutable state has one owner and one guard (`std::mutex` + `std::scoped_lock`, or
  `std::atomic` for a single counter/flag). Document which thread touches what.
- No `std::thread::detach`. Prefer the framework's executor or `std::jthread`.
- Hold locks briefly; never call unknown code or do I/O under a lock; one lock order.

## Performance

- Correct and simple first. Optimize only with a measured reason, and keep the measurement.
- Avoid accidental copies of large objects; `reserve` when the size is known and trusted; no
  `std::endl` in loops.

## Comments

- Explain **why** (constraint, contract reference, non-obvious trade-off), never restate what
  the code does. No commented-out code.

## Tests

- Behavior through the public interface; one behavior per test; the name states it.
- Boundaries at, below and above every limit; empty and maximum input; each error path;
  order of checks when several fail.
- Pure logic is tested without mocks, network or database.
- Parsers of untrusted input: a fuzz target (libFuzzer) and runs under AddressSanitizer and
  UndefinedBehaviorSanitizer in CI where the project supports it.

## AI anti-patterns - never

- An interface, factory, manager or "service" with a single implementation.
- `*Manager`, `*Helper`, `*Util`, `*Handler` classes that are bags of functions.
- Getters/setters for a struct with no invariant.
- Defensive checks for states the types already rule out; `nullptr` checks on references.
- `catch (...) {}` or logging and continuing as if nothing happened.
- Comments that narrate code (`// increment i`), banner comments, TODOs without an issue.
- Magic numbers and raw byte lists instead of named constants.
- A second helper that duplicates an existing one, or two local helpers where one is a special
  case of the other (`startsWith(x)` == `equalAt(0, x)`).
- One long function that mixes validation, parsing, formatting and response building.
- Simplified parsing of a specified format "good enough for the test" (e.g. reading only the
  low 7 bits of a variable-length integer) - implement the spec or state the limit.
- `std::shared_ptr` by default, `std::move` on `const`, returning `std::string_view` to a
  temporary.
- Editing, weakening or deleting a test to make it pass.
- Options, flags, templates or config for cases the task does not have.
