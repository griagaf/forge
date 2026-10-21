# Rust review checklist

The last lens of every review. Report only findings with confidence 80+ and a failure
scenario. `B` = blocking, `N` = note.

## Correctness
- B: every requirement and acceptance criterion of the brief is implemented; order of checks matches.
- B: bounds checked before every index, slice or offset derived from external data; `str` slices on char boundaries.
- B: overflow in size/offset arithmetic with untrusted values (`checked_*` missing); lossy `as` casts where the value matters.
- B: non-exhaustive handling of an enum through `_ =>` on the project's own enum.
- B: lossy UTF-8/OS-string/path conversion in a data path (not just display).

## Errors and panics
- B: `unwrap`/`expect`/`panic!`/indexing reachable from input, I/O, FFI, channels, locks or shared state.
- B: swallowed error (`let _ =`, `.ok()`, `unwrap_or_default` on a decision, `BufWriter` dropped unflushed, `JoinHandle` result ignored).
- B: internal error text (`to_string()`, SQL, paths, OS codes) crossing a public boundary.
- B: OS/FFI return value not checked; `GetLastError`/`errno` read too late.
- N: error type or logging style inconsistent with the surrounding code.

## Unsafe and FFI
- B: an `unsafe` block without a `// SAFETY:` line for each precondition, or a pro-forma one.
- B: a safe public function through which safe code can violate an inner unsafe precondition.
- B: a precondition of the soundness checklist (validity, bounds, lifetime, aliasing, initialization, drop, layout, panic safety, threads) not established.
- B: dangling `CString`/`CStr`/slice pointer; allocator mismatch; `Box::into_raw` not reclaimed exactly once.
- B: a panic can unwind across `extern "C"`, a window procedure or an OS callback.
- B: `unsafe impl Send/Sync` without a proof; a thread-affine wrapper that is `Send`.
- B: a resource from a foreign API not released on an early-return or error path.

## Concurrency
- B: a lock guard held across `.await`, I/O, FFI, a callback, emission or a dispatch.
- B: two locks taken in inconsistent order; re-entrant locking through callbacks.
- B: blocking work on async runtime workers; `block_on` inside async.
- B: a non-cancel-safe future in `select!`; state left inconsistent if a future is dropped mid-way.
- B: a callback-driven operation without an answer on every outcome (empty, dropped, cancelled, shutdown).
- B: a thread-affine API called from a thread it does not allow.
- B: fire-and-forget spawn whose failure nobody observes; unbounded channel from an unbounded producer.

## Security
- B: untrusted input reaching SQL, a shell, a filesystem path, an allocation size, a recursion depth or a deserializer without validation and limits.
- B: missing authorization on the specific object; fail-open defaults.
- B: secrets in logs, errors, `Debug` output or URLs; secrets compared with `==`; non-CSPRNG tokens.
- B: TLS validation disabled; hand-rolled crypto.
- B: new dependency without evaluation; risky `build.rs`/proc-macro; advisory in the tree.

## Architecture and minimality
- B: duplicates an existing helper or wrapper (name it with `path:line`).
- B: abstraction, trait, generic, option, feature or layer the brief did not ask for.
- B: the domain depends on an adapter, runtime or OS crate; a handler/command holds business logic.
- B: dead code left (old path, orphan helper, `#[allow(dead_code)]`).
- N: a function doing several nameable things; a file past 400 lines; `cfg` inside a function body.

## Readability
- B: magic number or string with meaning only in a comment.
- N: comment narrates code or exceeds the budget; a name does not say what it holds; free function imported by name instead of called through its module.

## Tests
- B: an acceptance criterion or boundary (at, below, above) untested; error paths untested.
- B: a test checks implementation details, was weakened, or the code special-cases test input.
- B: new `unsafe` without a test that exercises it (and miri where it applies).
- N: test name does not state the behavior; sleeps instead of controlled time.
