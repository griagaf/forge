# Rust style: rules, examples, edge cases

The rules from SKILL.md with examples and the sections that did not fit there. Violations as
a table: [antipatterns.md](antipatterns.md). Structure of crates and modules:
[architecture.md](architecture.md).

## Contents

1. Priorities and proportion
2. Names
3. Imports and the module tree
4. Types and public API
5. Traits, generics, lifetimes
6. Functions and control flow
7. Iterators and collections
8. Errors
9. Logging
10. Panics
11. Ownership and allocations
12. Paths and OS strings
13. Macros
14. Comments and docs
15. Tests
16. Cargo, features, dependencies, lints
17. Modern Rust (edition 2024)
18. Formatting

## 1. Priorities and proportion

On conflict: correctness → soundness (memory, threads, locks, panics) → security →
readability → architecture → portability → predictable errors → allocations.

Proportion: **the size of the solution equals the size of the task**. Every new entity -
module, type, trait, layer, feature flag - pays for itself in this change. Forwarding without
adapting is a paid indirection; exceptions are a deliberate `mod.rs` facade and a thin
boundary adapter (HTTP handler, IPC command), where forwarding *is* the job. Do not shred:
eight files of fifteen lines cost more than two of sixty. Simplify structure and entity count,
never correctness, error handling or thread boundaries.

Test before handoff: does the module explain itself in two sentences; does `mod.rs` show
what it does; can you follow the data from the entry point to the state without asking "why
is this layer here".

## 2. Names

```rust
fn process(x: &Envelope) -> bool                       // ❌ process what? what does bool mean?
fn is_visible_in_center(envelope: &Envelope) -> bool   // ✅
```

- Full words. `d`, `res`, `tmp`, `hdl`, `msgr`, `cfg2` are banned. Exceptions: `i` for an
  index, `e` in `map_err(|e| ...)`, `f` in `impl Display`.
- Functions: verb + object (`persist_envelope`); predicates `is_/has_/can_/should_`; getters
  without `get_` (`display_mode()`); `get` only for a real lookup (`map.get(id)`). Conversions
  follow the API guidelines: `as_` (cheap borrow), `to_` (expensive or owned), `into_`
  (consumes self).
- Unique **within its module**, not in the world: the module path gives uniqueness. If the
  qualified call reads badly (`source::get`), sharpen the verb (`source::cef_envelope`).
- The function does not repeat the module: `center::add()`, not `center::add_notification()`.
- Names reflect meaning, not type: `username`, `entry_count`, not `user_string`, `count_i32`.
  Untrusted values are named so: `raw_status`, `raw_payload`.
- `bool` parameters are almost always wrong: `show(ShowMode::Forced)`, not `show(true)`.
- One entity, one name across the code (not `envelope` here and `item` there).
- Types `UpperCamelCase`, acronyms as words (`HttpClient`, not `HTTPClient`); constants
  `SCREAMING_SNAKE_CASE`; crates `kebab-case` in Cargo, `snake_case` in code.

## 3. Imports and the module tree

**Free functions are called through their module; types, traits, constants and macros are
imported by name:**

```rust
use crate::notifications::ingest;          // ✅ ingest::remove(id)
use crate::notifications::ingest::remove;  // ❌ remove(id) - from where?
use crate::notifications::envelope::{Envelope, EnvelopeId};   // ✅ types by name
```

Exceptions: functions of `std` preludes and very common free functions the project already
imports by name (`std::mem::take`, `std::cmp::max`) - follow the neighbors.

- `super::super::` is banned. One `super::` is fine (tests, siblings); deeper → absolute
  `crate::...`.
- A path longer than ~5 segments or reaching into another module's internals is an
  architecture signal, not a line-length problem: lift the shared type, expose it through the
  neighbor's facade, or admit the boundary is wrong.
- All `use` at the top, grouped: `std`/`core`/`alloc` → external crates → `crate::` →
  `super::`/`self::`. A `use` inside a function only to bring a trait into scope.
- Facades re-export by name: `pub use inner::{A, b};`. `pub use inner::*` destroys the module
  boundary (exception: a pattern the project already uses deliberately).
- `mod.rs` (or `module.rs`, whichever the project uses) holds only `mod` declarations and the
  deliberate `pub use`; no logic.
- Everything not needed outside is private or `pub(super)`/`pub(crate)`. Cycles between
  modules are solved by extracting the shared type, not by mutual `use`.

## 4. Types and public API

- **Newtypes** for identifiers, units and validated values: `struct UserId(Uuid)`,
  `struct Millis(u64)`, `struct Utf8Path(..)`. A `String` id, `u64` timestamp and `i32`
  status code are bugs waiting for a swapped argument.
- **Make invalid states unrepresentable**: two `Option`s that cannot both be `Some` are an
  `enum`; a "state + flags" struct is often an enum of states, each carrying its data.
- **Parse, don't validate**: a constructor `TryFrom<&str> for Email` returns the validated type;
  inside the program, holding an `Email` is the proof. Fields private when an invariant exists.
- `Default` only when the default is meaningful: `EnvelopeId::default() == ""` silently
  creates invalid values.
- Public functions take exactly what they need: `&str`, `&Path`, `&[T]`, `impl AsRef<Path>`
  for convenience at an API edge - not "the whole context just in case".
- Return `Result<T, E>` for anything that can fail; never a `bool` "it worked" or a sentinel
  (`-1`, empty string).
- `#[must_use]` on functions whose result is the point (builders, pure computations,
  guards); `#[non_exhaustive]` on public enums/structs of a library that will grow.
- Derive deliberately: `Clone`/`Copy` on large structs invite copies; `Debug` on everything
  that does not hold a secret (secrets get a redacting `Debug`); `PartialEq`/`Eq`/`Hash`
  consistent with each other; `Ord` only with a meaningful order.
- No business logic in `Drop` and no polymorphism through `Deref`. `Drop` releases a resource
  or guarantees completion, explained in one line.
- Builders only when a type has many optional parameters and is constructed in many places;
  otherwise a plain struct literal with `..Default::default()` or a constructor.

## 5. Traits, generics, lifetimes

- A trait appears with its **second implementation** (a test fake counts only when the real
  dependency is slow, networked or non-deterministic - typical for ports in a hexagonal
  layout). One implementation behind a trait is dispatch nobody needed.
- Generic parameters only when the generality is used; a bound nobody needs and a five-line
  `where` for one call cost more than they give. If generics complicate the signature more
  than they simplify the body, do not generalize.
- `impl Trait` in argument position when genericity is real; `&dyn Trait`/`Box<dyn Trait>`
  when heterogeneous values or compile-time size matter. `Box<dyn Fn>` instead of a plain
  function or `fn` pointer is an allocation and dynamic dispatch for nothing.
- Implement standard traits (`Display`, `From`, `TryFrom`, `AsRef`, `FromStr`, `Error`,
  `IntoIterator`) instead of ad-hoc `to_x()`/`from_x()` when the semantics match.
- Lifetimes: rely on elision. Explicit `'a` in a public signature when the return really
  borrows from an argument. Lifetimes added "to make it compile" usually mean the type should
  own its data. A struct holding `&'a T` ties all its users to someone else's lifetime; state
  that outlives one call owns its data.
- Sealed traits for public traits users must not implement; extension traits only for real
  ergonomic gain on foreign types.

## 6. Functions and control flow

Flatten with early returns:

```rust
// not like this          |  // like this
if a {                    |  let Some(app) = APP.get() else {
    if let Some(x) = b {  |      warn!("app handle not set, skipping");
        work(x)           |      return;
    }                     |  };
}                         |  if !a { return; }
```

- `let ... else` for "extract or leave"; `?` for propagation; let chains (edition 2024)
  `if let Some(x) = a && x.is_ready() { ... }` instead of nested `if let`.
- `match` over enums is exhaustive - no `_ =>` arm on your own enums (it hides new variants);
  on foreign `#[non_exhaustive]` enums `_` is required and handled explicitly.
- Name magic values: `const MAX_IMAGE_BYTES: usize = 10 * 1024 * 1024;`. Keep a raw value
  only for diagnostics or compatibility (`raw_status`).
- A function mixing transformation + persistence + computation + notification is sent back
  regardless of length.
- Side effects are visible in the signature: `&mut self`, a returned `Result`, an explicit
  handle - not hidden globals.

## 7. Iterators and collections

- An iterator chain beats a manual loop **while it fits the eye**: three or four adapters;
  beyond that, name a step as a function or write a `for`.
- `collect()` into an intermediate `Vec` only to iterate again is a wasted allocation.
- Choose by access: `Vec` for sequences, `HashMap`/`BTreeMap` for lookup (`BTreeMap` for
  deterministic order - logs, output, hashing of state), `HashSet` for membership,
  `VecDeque` for queues. Linear `iter().find()` over a growing collection in a hot path →
  a map.
- Pre-size when the size is known (`with_capacity`) **and trusted** - never from untrusted
  input without a cap (security.md). Reuse buffers (`clear()`), take instead of clone
  (`std::mem::take`, `Option::take`).
- `entry()` instead of `contains_key` + `insert`; `retain` instead of collecting indices to
  remove; `extend` instead of pushing in a loop.
- No blind indexing: `.get(i)`, `if let`, iterators, `split_first`, `chunks_exact`.
  `slice[i]` only where the bound is proven right next to it.

## 8. Errors

```rust
#[derive(Debug, thiserror::Error)]
pub enum ImportError {
    #[error("file is larger than {limit} bytes")]
    TooLarge { limit: usize },
    #[error("row {row}: {reason}")]
    InvalidRow { row: usize, reason: &'static str },
    #[error("cannot read {path}")]
    Io { path: PathBuf, #[source] source: std::io::Error },
}
```

- **Libraries and modules**: a typed enum per module (or per operation family) with
  `thiserror`. Variants mean something the caller can act on; `#[source]` keeps the chain.
  `Other(String)`/`Unknown(String)` variants are banned - they are a stringly typed escape.
- **Binaries and top-level glue**: `anyhow`/`eyre` with `.context("what we were doing")` is
  fine; it never crosses a public boundary.
- **A public boundary** (HTTP response, IPC/Tauri command, FFI, library API) gets a stable,
  documented error: an enum with a code and a message meant for that consumer, plus explicit
  conversions from internal errors. The criterion for "external variant or log line": **can
  the consumer react to it?** "Not available", "result lost", "too large" - yes. "Handle is
  null", "OS returned 0", "wrong thread", "app handle not set" - no: log it, map to a generic
  external variant.
- Never `err.to_string()` or `format!("{e}")` into an external error: internal details leak
  and the consumer cannot match on them.
- `?` that lets an OS/FFI error escape as a contract is a bug: map it at the boundary (log
  inside, project error outside).
- `map_err(|e| ...)` keeps the cause (`#[source]`) or logs it; never drops it silently.
- `let _ = fallible();` only for provably irrelevant failures (fire-and-forget send to a
  receiver that may be gone), with a one-line reason.
- `Error` types are `Send + Sync + 'static` so they cross threads and box into `anyhow`.

## 9. Logging

Use the project's crate - `tracing` (preferred for async and services: spans, structured
fields) or `log`. Import the macros at the top (`use tracing::{info, warn};`), no inline
`tracing::warn!` scattered through the code.

```rust
#[tracing::instrument(skip(data), fields(bytes = data.len()))]
fn import_csv(data: &str) -> Result<usize, ImportError> { ... }
info!(rows, bytes = data.len(), "csv imported");      // ✅ fields, no payload
info!("csv imported: {data}");                         // ❌ leaks credentials
```

- A log line lets you reconstruct events: identifiers, counts, sizes, codes, the operation.
  With `log`, prefix the function: `warn!("[import_csv] row {row} skipped: {reason}")`.
- Levels: `error` - an operation failed and someone should look; `warn` - degraded but
  handled; `info` - lifecycle and business events; `debug`/`trace` - diagnostics.
- **Never log** secrets, tokens, passwords, keys, session ids, personal data, raw payloads or
  full request bodies. Wrap secrets in a type whose `Debug` redacts (`secrecy::SecretString`).
- No `println!`/`eprintln!`/`dbg!` outside CLIs' user output and tests.
- Do not log and return the same error at every layer: log where it is handled, propagate
  otherwise.

## 10. Panics

A panic is a bug report, not error handling.
- Banned on recoverable paths: user/network/file input, I/O, FFI, channels, locks, shared
  state, configuration. `let ... else` + log + project error instead.
- `unwrap()` is acceptable only in tests, in `const`/static initialization of literals, and
  right after a check that proves it (prefer restructuring so the check produces the value).
- `expect("invariant: ...")` documents a proven invariant; the message says why it cannot
  fail, not what failed.
- Lock poisoning: with `std::sync::Mutex`, decide once per project: recover
  (`lock().unwrap_or_else(PoisonError::into_inner)`) where the data stays consistent, or treat
  poisoning as fatal by design - never sprinkle `unwrap()`.
- `todo!`, `unimplemented!`, `unreachable!` do not ship; `unreachable!` only where the type
  system cannot express an invariant proven next to it.
- Panics never unwind across FFI (systems.md) and never in `Drop` (a panic during unwinding
  aborts).
- Arithmetic: debug builds panic on overflow, release wraps silently - use `checked_`,
  `saturating_`, `wrapping_` deliberately for sizes, offsets, counters and money.

## 11. Ownership and allocations

```rust
// API on &str; ownership is taken only where it must move into another thread/task
pub async fn add_password(url: &str, username: &str) -> Result<(), PmError> {
    let (url, username) = (url.to_owned(), username.to_owned()); // right before the move
    ...
}
```

- Many `.clone()`s signal an architecture problem: clone at a real ownership or thread
  boundary, not to satisfy the borrow checker. Clones forced by a callback's lifetime are
  localized in one place. Never clone a collection under a lock - take what you need.
- Take `&str`/`&[T]`/`&Path`; return owned values. `Cow<'_, str>` when a function usually
  returns its input unchanged. `impl Into<String>` only at ergonomic API edges.
- `Arc` only for real shared ownership; `Arc<Mutex<..>>` where passing a value or a channel is
  enough is contention for nothing. `Rc`/`RefCell` never in multithreaded code.
- Lossy `as` casts (`i64 as i32`, `usize as u32`, `f64 as u64`) where correctness matters →
  `try_from()` with handling; `as` stays for widening that cannot lose (`u8 as u32`) or is
  replaced by `From`.
- `Box<[T]>`/`Arc<str>` for immutable owned data shared or stored long; `SmallVec`/arenas only
  with a measurement.

## 12. Paths and OS strings

Any `Path → String → Path` round trip can lose data. Stay in `Path`/`PathBuf` and
`OsStr`/`OsString` until a boundary truly needs UTF-8.

- Build with `join`, never `format!("{dir}/{name}")`. Extension via `path.extension()`, not
  `ends_with(".txt")`. Do not parse paths by hand: `file_name()`, `parent()`, `file_stem()`,
  `components()`, `ancestors()`, `starts_with()`, `strip_prefix()`.
- `join` with an absolute path **replaces** the base - untrusted names must be validated
  (security.md).
- Environment: `env::var_os`, not `env::var`, unless UTF-8 is required and handled.
- Windows: read with `OsString::from_wide` (not `from_utf16_lossy`), pass with
  `encode_wide()` plus a terminating `0` (systems.md).
- Comparing paths: `Path::new("/tmp/a/../f") == Path::new("/tmp/f")` is `false`; there is no
  universal answer; `canonicalize` normalizes but needs the file to exist and resolves
  symlinks; on Windows it returns `\\?\` paths.
- The UTF-8 boundary exists only for a consumer that needs text, and it must not be lied to:

  ```rust
  let Some(name) = path.file_name().and_then(|n| n.to_str()) else {
      warn!(path = %path.display(), "skipping non-UTF-8 file name");
      return None; // or an explicit error - per contract
  };
  ```
  `to_string_lossy()` is for display and logs only, never for data sent onward.

## 13. Macros

Write a macro only when a function or generic cannot (syntax, type names, generated
`impl`s), the repetition is real and already threefold, and the macro lives next to what it
generates with an obvious name. A macro to save two lines hurts: it hides from go-to-
definition, breaks highlighting and obscures type errors. Reuse the project's macros instead
of writing a second one with a similar meaning. Procedural macros are a separate crate and a
build-time dependency - a decision for the user.

## 14. Comments and docs

The craft budget applies (≤ 5 % of lines, five reasons, one line each). Rust specifics:
- `// SAFETY:` above every `unsafe` block: one line per precondition of the operation; not
  counted in the budget (systems.md).
- `///` on public items states what the signature cannot: when to call, errors (`# Errors`),
  panics (`# Panics`), safety (`# Safety` on every `unsafe fn`), an example for non-obvious
  APIs (doc tests run). Not on private items, not repeating the signature.
- `//!` preamble: 1-3 lines, what the module does. No design essays.
- No `// ===== SECTION =====` (split the file), no commented-out code, no `TODO` without what
  and why, no "temporary" markers.
- Other people's comments are not rewritten, translated or deleted unless the change made them
  wrong; your own comments from earlier sessions are ordinary code.

## 15. Tests

- Unit tests in `#[cfg(test)] mod tests` at the end of the file for pure logic (conversions,
  parsing, geometry, state machines); integration tests in `tests/` through the public API.
  Follow the project's layout and naming.
- Test **pure** functions. If a test needs a window, an OS session or a runtime thread,
  extract the pure part and test it; the platform part stays under an integration test
  marked `#[ignore]` with the reason, or manual verification stated in the handoff.
- One behavior per test; the name states the case: `rejects_file_above_limit`,
  `skips_non_utf8_path`, not `test_path_1`. Parametrize with `rstest` or a table loop if the
  project uses it.
- Invariants → `proptest`/`quickcheck`; output formats → snapshot tests (`insta`) when the
  project uses them; parsers of untrusted input → `cargo fuzz` targets (security.md);
  concurrent primitives → `loom` (async.md); `unsafe` → run under `miri` (systems.md).
- Ports and adapters: test the domain with in-memory fakes of its ports (a `testkit` crate if
  the workspace has one); mock libraries (`mockall`) only at real system edges.
- `unwrap`/`expect` are fine in tests. No `sleep`; inject time (`tokio::time::pause` with
  `start_paused`, a clock trait already in the project).
- Do not build test infrastructure on the side of a feature: if the crate has no tests yet,
  adding the first is fine, a framework is a separate decision.

## 16. Cargo, features, dependencies, lints

- New dependency: what it solves, why existing ones (std, current deps behind a feature) do
  not, the evaluation from research.md - said to the user **before** adding it.
- Workspaces: versions in `[workspace.dependencies]`, members use `dep = { workspace = true }`;
  lints in `[workspace.lints]` and `[lints] workspace = true` in members.
- Features are additive and minimal; `default-features = false` where the project already
  trims; platform deps in `[target.'cfg(...)'.dependencies]`.
- Feature flags and `cfg` live at module boundaries, not sprinkled through function bodies.
- Useful lints to propose when a project has none (do not change the project's lint policy
  without asking): `unsafe_op_in_unsafe_fn = "deny"`, `missing_debug_implementations`,
  clippy `undocumented_unsafe_blocks`, `multiple_unsafe_ops_per_block`, `unwrap_used` and
  `expect_used` (with `allow-unwrap-in-tests = true` in `clippy.toml`), `panic`, `dbg_macro`,
  `todo`, `print_stdout`, `await_holding_lock`, `large_futures`, `cast_possible_truncation`,
  `indexing_slicing` and `arithmetic_side_effects` for parsers of untrusted input.
- `#[expect(lint, reason = "...")]` instead of `#[allow]` - it fails when the reason
  disappears. `#[allow(dead_code)]` almost always means "delete the code".
- Supply chain gates: `cargo deny check` (advisories, licenses, bans, sources) or
  `cargo audit`; `cargo machete`/`cargo udeps` for unused deps; libraries:
  `cargo semver-checks` before a release; MSRV declared in `rust-version` and respected.

## 17. Modern Rust (edition 2024)

Use what the project's toolchain (`rust-toolchain.toml`, `rust-version`) supports:
- let chains in `if`/`while`; `let ... else`.
- `#[expect]` with `reason`; `#[diagnostic::on_unimplemented]` for library traits.
- `LazyLock`/`OnceLock` from std instead of `lazy_static`/`once_cell`.
- `c"..."` C-string literals for FFI constants; `&raw const`/`&raw mut` instead of
  `addr_of!`; strict-provenance APIs (`ptr.addr()`, `with_addr`, `expose_provenance`).
- Edition 2024: `unsafe extern "C" { ... }` blocks; `#[unsafe(no_mangle)]`,
  `#[unsafe(export_name)]`, `#[unsafe(link_section)]`; `std::env::set_var`/`remove_var` are
  `unsafe` (racy with other threads reading the environment - set env before spawning threads,
  or pass config explicitly); `unsafe_op_in_unsafe_fn` warns by default; RPIT captures all
  in-scope lifetimes (use `+ use<..>` to narrow); `if let` scrutinee temporaries drop before
  `else` (fixes lock-held-in-else surprises).
- Async closures (`async || {}`) and `AsyncFn*` bounds instead of `Fn() -> impl Future`.
- `core::error::Error` for `no_std` crates; `std::fs::exists`, `File::create_new` (atomic
  "create only if absent").

## 18. Formatting

`cargo fmt` before handoff; the project's `rustfmt.toml` wins. Imports and module order as in
neighboring files. `#[allow]`/`#[expect]` only with a reason that the cause cannot be removed.
