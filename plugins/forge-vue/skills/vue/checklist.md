# Vue + TypeScript review checklist

The last lens of every review. Report only findings with confidence 80+ and a failure
scenario. `B` = blocking, `N` = note.

## Correctness and contracts
- B: every requirement and acceptance criterion of the brief is implemented.
- B: a generated file edited by hand; a parallel string-named transport next to a typed command/event.
- B: a frontend decision duplicating one the backend owns; a fallback that decides when the owner did not answer.
- B: data used before its source is ready; emit-order assumptions not met.

## Lifecycle and async
- B: a listener, timer, observer or out-of-scope watcher without a disposal point; registration after `await` relying on scope disposal.
- B: a late response (after unmount, window close or a newer request) mutates state.
- B: a request/response used where the receiver may be gone (focus-stealing actions, closing overlays).
- B: a floating promise whose rejection nobody handles; an empty `catch` without a reason.

## Reactivity and state
- B: a side effect in `computed`; a `watch` on a wider source than the result depends on, triggering work or IPC.
- B: a second copy of state owned elsewhere; a module singleton without a comment.
- N: deep reactivity on large replaced-as-a-whole data; template computations repeated instead of `computed`.

## Layers and modules
- B: an import up the ladder; an import into another window's or module's internals; `export *` in a barrel.
- B: duplicates an existing composable, store, helper or channel (name it with `path:line`).
- B: abstraction, option or layer the brief did not ask for; dead exports without consumers.

## Types
- B: `any`, `@ts-ignore`, unexplained `@ts-expect-error`/`eslint-disable` in hand-written code.
- B: external data trusted without runtime validation or a generated contract.
- N: several booleans where a discriminated union fits; `enum` instead of an `as const` object.

## Security
- B: `v-html`/`innerHTML` with unsanitized data; user URLs in `:href`/`:src`/`open` without scheme checks; open redirect.
- B: a secret in the bundle (`VITE_*`), tokens in `localStorage` (web) or plain storage (desktop), secrets in logs.
- B: `postMessage` without origin checks; prototype pollution from merging untrusted JSON.
- B: Tauri capability broader than the feature; remote content with IPC access; CSP weakened.

## UI quality
- B: user-visible text outside i18n; nested interactive elements; an action unreachable by keyboard.
- N: index keys on changing lists; timers guessing animation durations; `console.*`.

## Tests
- B: an acceptance criterion, a race (late response) or a cleanup path untested.
- B: a test asserts internals or was weakened; snapshots as the only assertion.
- N: test names do not state the rule.
