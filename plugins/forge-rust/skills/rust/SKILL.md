---
name: rust
description: Rust standard for writing, refactoring and reviewing any Rust - research of the existing solution first, proportionate architecture of crates and modules, module::function calls, strict comment budget, honest types, error and logging design, backend services, systems code with unsafe, FFI and OS APIs (Win32, POSIX, macOS), async and concurrency, security, tests and Cargo. Routes the task to the modules it needs.
paths:
  - "**/*.rs"
  - "**/Cargo.toml"
---

# Rust

The standard for all Rust: libraries, services, desktop/Tauri backends, CLIs, systems code.
Goal: code that reads right the first time, **does not grow from session to session**, and is
sound across threads, locks, panics, platforms and the unsafe boundary.

**Project rules win.** CLAUDE.md, the docs in `.claude/forge.json`, `clippy.toml`,
`rustfmt.toml`, `[workspace.lints]` and the code around you override this pack where they
differ. Match the neighbors: naming, error types, logging crate, module layout.

The language-agnostic base (proportion, reuse, duplicates, naming, comment budget, handoff)
is the forge `craft` methodology; this pack adds Rust. Loaded without forge? The essentials of
craft are repeated in [style.md](style.md).

## Route the task

Read the modules the task needs **before the first line of code**. Several apply at once.

| Module | Read when | Always for |
|---|---|---|
| [research.md](research.md) | any change | every task - existing code, crates, OS docs |
| [style.md](style.md) | any change | every task |
| [architecture.md](architecture.md) | new crate, module, layer, trait, public API, feature flag, or a boundary moves | design, review |
| [backend.md](backend.md) | HTTP/gRPC handlers, Tauri/IPC commands, DB, queues, config, HTTP clients, services | - |
| [systems.md](systems.md) | `unsafe`, `extern`, FFI, `windows`/`windows-sys`/`libc`/`nix`/`rustix`/`objc2`, handles, processes, filesystem, `cfg(target_os)` | - |
| [async.md](async.md) | `async`, tokio, threads, `Mutex`/`RwLock`/atomics, channels, callbacks from other threads | - |
| [security.md](security.md) | untrusted input, parsing, auth, secrets, crypto, new dependencies, build scripts | review, audit |
| [antipatterns.md](antipatterns.md) | before handing off | self-check of the diff |
| [checklist.md](checklist.md) | reviewing | review |

Signals in the code: `unsafe`, `extern "`, `*const`/`*mut`, `HANDLE`, `HRESULT`, `RawFd` →
systems; `async fn`, `.await`, `tokio::`, `spawn`, `Mutex`, `Arc<` → async; `axum`, `tower`,
`sqlx`, `reqwest`, `#[tauri::command]`, `serde` at a boundary → backend.

## Order of work

Copy into the reply and tick as you go:

```
- [ ] 1. Research: read the target, its mod.rs, callers, 2-3 different neighbors; inventory written
- [ ] 2. Research: searched for existing helpers, crates already in Cargo.toml, std/OS solutions
- [ ] 3. Boundary: input, output, owner, thread/runtime, platforms, behavior on error, caller
- [ ] 4. Code: guard clauses, honest types, project errors, budgets kept, modules' rules applied
- [ ] 5. Cleanup: removed what the change replaced; named what was removed
- [ ] 6. Scan: antipatterns.md over the diff (+ checklist.md for systems/async/security code)
- [ ] 7. Checks: cargo fmt, cargo clippy (project flags), targeted tests, then the gates
```

**Steps 1-2 are never skipped**, not even for a one-line fix. Without them the repository
decays mechanically: each session adds a third variant of what exists twice and none deletes
the first. Write the inventory (reuse / not a fit / duplicate / remove / leave), or say
explicitly that there is nothing for each line.

## Budgets

| What | Norm | Limit |
|---|---|---|
| function | ≤ 25 lines | 40 |
| parameters | ≤ 3 | beyond: an input struct |
| nesting | ≤ 2 | 2 |
| file | ≤ 250 lines | 400 → split by responsibility |
| comments | ≤ 5 % of lines | `// SAFETY:` not counted |
| `//!` preamble | 1-3 lines | 3 |
| line | `rustfmt` (100) | 100 |
| `crate::` path segments | ≤ 5 | beyond: the module boundary is wrong |

Exceeding a limit is not a reason for `#[allow]`/`#[expect]`; it means the boundary is in the
wrong place.

## The rules that matter most

- Comments: the name explains, a comment records what no name can - five reasons, one line
  each (invariant, foreign API surprise, thread binding, call order, why `unsafe` is sound).
  Never narration, design essays, history, banners, commented-out code.
- Free functions are called through their module (`ingest::remove(id)`); types, traits,
  constants and macros are imported by name. No `super::super::`.
- Honest types: newtypes for ids and units, enums for variants, `Result` not `bool`,
  invalid states unrepresentable, validation in constructors.
- Errors: typed per module (`thiserror`); `anyhow` only in binaries/top-level glue; a public
  boundary (HTTP, IPC, FFI, library API) gets a stable error with a meaning, never
  `err.to_string()` of an internal error. OS/FFI details go to the log.
- No `unwrap`/`expect`/`panic!`/indexing on recoverable paths: input, I/O, FFI, channels,
  locks, shared state. Panics never cross FFI.
- Locks are short and **never held across `.await`, I/O, FFI, callbacks or event emission**.
- `unsafe`: minimal blocks, a `// SAFETY:` line per precondition, safe wrappers own resources
  and invariants, every OS call's result checked.
- Paths stay `Path`/`OsStr` until a boundary needs UTF-8; `join`, not `format!`.
- Code builds on every supported OS: one signature per platform-neutral function, `cfg` at
  module boundaries, explicit "not available" instead of silent emulation or panics.
- A new dependency is a decision for the user, with the evaluation from research.md.

## Handoff

Say honestly: what ran (`cargo fmt --check`, `cargo clippy ...`, tests, miri/sanitizers if
`unsafe` changed) and the result; what did not run and why; which platform or runtime path
stays unverified; **what was removed**; which duplicate was tolerated as a second case.
