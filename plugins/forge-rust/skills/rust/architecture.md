# Architecture: crates, modules, boundaries

Read when adding a crate, a module, a layer, a trait or public API, or when a boundary moves.
The rule above all: **follow the architecture the project already has** (its
`docs/architecture.md`, workspace layout, neighbors). This file is how to decide when the
project has not decided yet, and how to keep a structure from rotting.

## Contents

- Design the boundary before code
- Layers and dependency direction
- Workspace and crates
- Modules inside a crate
- Ports and adapters (traits at the boundary)
- State and ownership
- Public API surface
- Platform-specific code
- Growth: when to split, when not to

## Design the boundary before code

Answer before writing: **input, output, owner of the data, thread/runtime it runs on,
supported platforms, behavior on error, caller**. One missing answer means the boundary is
not found yet. Write it in the plan, not in the code.

## Layers and dependency direction

Dependencies point **one way**, from outer to inner:

```
entry points      main, Tauri commands, HTTP routes, CLI      adapt input, call the app, map errors
application       use cases / orchestration                   sequencing, transactions, policies
domain            types, rules, state machines                pure: no I/O, no runtime, no OS, no clock
adapters          storage, network, LLM, OS, UI bridge        implement ports, translate errors
```

- The **domain** knows nothing about frameworks, async runtimes, databases, the OS or
  serialization formats of the transport. It is synchronous where possible, deterministic,
  and tested without mocks.
- Adapters depend on the domain (they implement its ports); the domain never depends on
  adapters. The composition root (the binary, the Tauri `setup`) wires them.
- Entry points are **thin**: convert transport values to domain values, call one function,
  convert the result and the error. Logic in a handler is a defect.
- A low-level module that knows about its callers (`store` knows `command`) is an inverted
  dependency; it becomes a cycle within a few commits.
- Events go **outward** (to the UI, to subscribers). Emitting an event to yourself instead of
  calling a function makes control flow untraceable.

Scale it to the project: a 500-line CLI does not get four crates. The layers can be modules
of one crate; the direction rule still holds.

## Workspace and crates

Split into crates when it buys something real:
- **compile-time isolation** of a pure core from heavy dependencies (the domain crate has no
  `tokio`, `sqlx`, `windows`);
- **enforced dependency direction** (the compiler forbids `core → storage`);
- **independent reuse or publication**;
- **build time** of large codebases.

Not for "tidiness": every crate adds a `Cargo.toml`, a public API to keep stable, and
cross-crate generics or trait objects. A test-support crate (`testkit`) holding fakes of the
ports is a good split - fakes stay out of production builds.

Workspace rules: shared versions in `[workspace.dependencies]`, shared lints in
`[workspace.lints]`, one `rust-toolchain.toml`, `resolver = "3"` with edition 2024. Crate
names say the role (`app-core`, `app-storage`), not `utils`/`common`/`shared` (dumping
grounds).

## Modules inside a crate

- A module has **one responsibility**, explainable in two sentences. Typical roles of the
  files of a non-trivial module: `state.rs` (the owner of mutable state), `conversions.rs`
  (pure DTO ↔ domain mapping), `ops.rs` (the operations), `observer.rs`/`events.rs` (inbound
  notifications), `import.rs`/`export.rs`, `error.rs`.
- A directory module with a thin `mod.rs`: `mod` declarations + the deliberate public API by
  name. Internals are `pub(super)` / `pub(crate)`.
- Shared code goes to the narrowest common owner: same file → private fn; same module → a
  new file with a named role; two modules → the module that owns the concept, called by both;
  never "upwards for symmetry".
- **Structural duplicates** are parameterized by a small `Copy` enum selector, not by flags:

  ```rust
  #[derive(Clone, Copy)]
  enum PasswordOp { Add, Update, Remove }        // one algorithm, three entry points
  async fn run_password_op(op: PasswordOp, entry: &EntryRef<'_>) -> OpResult { ... }
  ```

## Ports and adapters (traits at the boundary)

A trait at a boundary is justified when there are two implementations **now**: the real
adapter and a fake for tests of a slow/non-deterministic dependency (LLM, network, OS
screen, clock), or two real backends. Then:
- the trait lives with its **consumer** (the domain/application), named by role
  (`PlanStore`, `Clock`, `ScreenReader`), with domain types in its signature - never transport
  or library types (`sqlx::Row`, `reqwest::Response`);
- its errors are domain errors; adapters translate library errors;
- `async` traits: native `async fn` in traits for static dispatch; `dyn` needs boxing
  (`async-trait` or manual `Pin<Box<dyn Future>>`) - choose by whether you need trait objects;
- keep ports small (interface segregation): three methods used together, not twenty.

## State and ownership

- Every piece of state has **one owner**. One truth in two places (a cache and a store, a UI
  DTO and a domain model) without an explicit sync rule desyncs - only a matter of time.
- Pass dependencies explicitly (constructor arguments, an app state struct). Global mutable
  state (`static` + `OnceLock`/`LazyLock` + lock) only when a runtime or FFI callback demands it
  (a C callback without user data, an OS hook); then initialization and shutdown are in one
  `state.rs`, and every reader handles "not initialized".
- `OnceLock` "to avoid passing a dependency" is a defect.
- Transport DTOs (serde structs of the API/IPC) are not domain models: explicit conversions in
  one module, so a field rename in the API does not ripple through the domain.

## Public API surface

- Expose the minimum: what callers need, by name. Everything else private.
- Breaking changes to a public API, a serialized format, a database schema or an IPC contract
  need a migration path and the user's decision.
- Library crates: `#[non_exhaustive]` on growing enums/structs, sealed traits where users
  must not implement, `cargo semver-checks` before release, MSRV in `rust-version`.
- Generated bindings (e.g. `tauri-specta`, `bindgen`, `prost`) are the contract: regenerate,
  never edit by hand.

## Platform-specific code

Decide before code: which OS are supported now and later, where shared logic lives, whether
the signature is identical on all of them.

| Layout | When |
|---|---|
| `mod windows; mod linux; mod macos;` + a neutral facade | each OS implementation fits a file |
| the same + `common.rs` | notable shared logic |
| flat files + a directory for the complex OS | one OS needs several responsibilities |
| `#[cfg(target_os = "macos")] mod macos; #[cfg(not(...))] mod other;` | behavior splits in two, not three |
| one OS only + explicit "not available" elsewhere | others deliberately unsupported |
| no `cfg` at all | pure logic, no platform |

Pick the layout the project already uses for similar code; do not invent a new one.

- **One signature on every platform** for a platform-neutral function; implementations
  differ. Otherwise `cfg` leaks into callers.
- Not available on a platform → `Err(Error::NotAvailable)` plus a log line, or a deliberate
  logged no-op - never a missing file that breaks the build for that OS, never silent
  emulation, never a panic.
- `cfg` attributes at module boundaries; `cfg` scattered through a function body means the
  platform part belongs in the platform file.
- A shared platform layer (RAII wrappers over handles, DPI/scale helpers, device watchers) is
  checked **before** writing a new wrapper, and a wrapper moves there when a second module
  needs it - not earlier.

## Growth: when to split, when not to

- Split when parts have **different reasons to change**; do not split because of line count.
  A large module that owns one indivisible piece of state (a window registry, a connection
  pool) is fine - splitting it creates two modules mutating one registry plus sync.
- A file crossing 400 lines is split by responsibility **in the same change**, not later.
- A refactor must shrink the code; if "simplification" added lines, it did not simplify.
- Before splitting a messy module, clean it (dead code, noise, indirection, names,
  duplicates) - otherwise you file the same mess into folders.
