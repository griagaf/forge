# C++ review checklist

Report only findings with confidence 80+. `B` = blocking, `N` = note.

## Correctness
- B: every behavior and edge case of the brief is implemented; order of checks matches.
- B: bounds checked before every indexed or offset access to external data.
- B: integer overflow on size arithmetic (`offset + len` with untrusted `len`).
- B: signed/unsigned mismatch that changes a comparison result.

## Lifetime and resources
- B: dangling `string_view`/`span`/reference/iterator; reference captured in a coroutine or
  callback that can outlive the owner.
- B: resource not released on an early return or exception path.
- B: `shared_ptr` cycle; ownership unclear between two objects.

## Concurrency
- B: shared mutable state without a guard; lock held during I/O or a callback.
- B: counter or flag updated non-atomically from several threads.

## Errors
- B: swallowed exception; error path that returns success.
- B: internal details (SQL, paths, stack, upstream messages) reach the user.
- N: error type inconsistent with the surrounding code.

## Minimality and reuse
- B: duplicates an existing helper in the codebase (name it, with `path:line`).
- B: abstraction, option or layer the brief did not ask for.
- N: function doing several nameable things; split suggested.

## Readability
- B: magic number or byte sequence with meaning only in a comment.
- N: comment narrates code; name does not say what it holds.

## Tests
- B: a brief case or boundary (at, below, above) is untested.
- B: test checks implementation details or was weakened to pass.
- N: test name does not state the behavior.
