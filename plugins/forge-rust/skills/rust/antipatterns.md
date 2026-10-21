# Anti-patterns: scan the diff before handoff

Go through the tables over your diff. Format: **symptom → do instead**. Reasons are in
[style.md](style.md) and the domain modules.

## Contents

- A. Names
- B. Calls and imports
- C. Comments
- D. Architecture and growth
- E. Types and public API
- F. Functions and control flow
- G. Errors and logging
- H. Panics
- I. Ownership and allocations
- J. Async and locks
- K. Unsafe and FFI
- L. OS APIs
- M. Paths and OS strings
- N. Cross-platform
- O. Backend
- P. Entropy: traces of earlier sessions

## A. Names

| Symptom | Do instead |
|---|---|
| `d`, `res`, `tmp`, `hdl`, `msgr`, `cfg2`, `n` | `time_until_expiry`, `parsed_entries`, `notification_id` (exceptions: `i`, `e` in `map_err`, `f` in `Display`) |
| `process()`, `handle()`, `manage()`, `run()`, `update()` without an object | `store::persist(envelope)`, `center::refresh_badge(envelope)` |
| `fn visible(&self) -> bool` | `fn is_visible(&self) -> bool` |
| `get_display_mode()` on a plain getter | `display_mode()`; `get` only for lookups |
| `user_string`, `count_i32`, `entries_vec`, `opt_path` | `username`, `entry_count`, `entries`, `config_path` |
| `fn show(force: bool)` → `show(true)` | `fn show(mode: ShowMode)` → `show(ShowMode::Forced)` |
| one entity called `envelope`/`notif`/`item` in different files | one name everywhere |
| `Manager`, `Helper`, `Utils`, `Common`, `Data`, `Info`, `Misc` types/modules | name = responsibility |

## B. Calls and imports

| Symptom | Do instead |
|---|---|
| `use …::ingest::remove;` → `remove(id)` | `use …::ingest;` → `ingest::remove(id)` |
| `center::add_messenger_notification()`, `store::store_save()` | `center::add()`, `store::save()` |
| `source::get()` - meaningless after qualification | sharpen the verb: `source::cef_envelope()` |
| mixed `ingest::remove(..)` and bare `update(..)` in one function | one way of calling the module |
| `use super::super::…` | absolute `use crate::…` |
| `crate::` path of 6+ segments or into another module's internals | lift the type or expose it through a facade |
| `use foo::*`, `pub use inner::*` | names listed (except a deliberate project pattern) |
| `use` inside a function to shorten names | at the top; inside only to bring a trait into scope |
| logic in `mod.rs` | only `mod` and deliberate `pub use` |
| `pub` on an internal helper | `pub(super)` / `pub(crate)` |
| `a` uses `b` and `b` uses `a` | extract the shared type |
| a low-level module knows its callers | dependencies only point inward/down |

## C. Comments

Over-commenting is as bad as under-commenting. Budget ≤ 5 % of lines, `//!` ≤ 3 lines.

| Symptom | Do instead |
|---|---|
| `count += 1; // increment the counter` | delete |
| `let d = …; // days` | `let days = …;` |
| a paragraph of design rationale or rejected alternatives | commit message and reply, not code |
| history: "used to be", "tried X" | git |
| an 8-10 line `//!` explaining why the module is shaped this way | 1-3 lines: what it does |
| `///` on a private item or repeating the signature | delete |
| `// ===== HELPERS =====` | split the file |
| commented-out code | delete |
| `// TODO` / `// FIXME` without what and why | context or delete |
| editing, translating or deleting **someone else's** comments | leave (unless your change made them wrong) |
| your own outdated comment from an earlier session | fix or delete like code |
| `unsafe {}` without `// SAFETY:` per precondition | add them |
| **missing** one line where an invariant, foreign API surprise, thread binding or call order is non-obvious | add exactly one line |

## D. Architecture and growth

| Symptom | Do instead |
|---|---|
| a fat handler/command with domain logic and state | the entry point adapts and calls the application |
| own mutex-store / runtime / error type next to the project's | reuse the existing one |
| a dump module doing everything | split by responsibility: state, conversions, ops, observer, import |
| one function: transform + persist + compute + emit | focused functions |
| one truth in two places without a sync rule | one owner |
| transport DTO used as domain model (or the reverse) | explicit conversions in one module |
| `OnceLock` "to avoid passing a dependency" | pass it; globals only for runtime/FFI needs |
| emitting an event to yourself instead of calling | events go outward |
| trait, builder, registry and four files for a 20-line function | a solution the size of the task |
| a function that only forwards a call | remove (except a facade or a thin boundary adapter) |
| a parameter, flag or generic with one value in the whole codebase | remove; bring it back with the second caller |
| shared `run_op` with six flags for two dissimilar cases | two honest functions; extract at three |
| eight files of fifteen lines | split by responsibility, not by lines |
| DTO → internal DTO → domain where two hops change nothing | one conversion |
| a branch for a case impossible by meaning | change the type so the case cannot exist |
| the domain crate depends on `tokio`/`sqlx`/`windows`/`reqwest` | port in the domain, adapter outside |
| drive-by refactoring outside the task inflating the diff | tell the user, do not touch |

## E. Types and public API

| Symptom | Do instead |
|---|---|
| `String` id, `u64` timestamp, `i32` status code | newtypes |
| `fn apply(action: &str)` | `fn apply(action: ConflictAction)` |
| two `Option`s that cannot both be `Some` | an enum |
| `bool` "did it work" | `Result` |
| trait with one impl, generic "for the future", `Box<dyn Fn>` instead of a function | abstraction with the second implementation |
| `enum Error { Other(String) }` | variants with meaning |
| public fields with an invariant | private fields + validating constructor |
| business logic in `Drop`, polymorphism via `Deref` | `Drop` releases resources only |
| `Default` with a meaningless default (empty id) | do not implement it |
| a 20-arm `match` on strings | an enum or a table |
| a function takes the whole context "just in case" | exactly `&str` / `&Path` / `&[T]` |
| explicit lifetimes added "to make it compile" | the type should own its data |
| `#[derive(Debug)]` on a struct with a secret | a redacting `Debug` / secret types |
| `_ =>` on your own enum | exhaustive match |

## F. Functions and control flow

| Symptom | Do instead |
|---|---|
| a 40+ line function or one that "does everything" | split into focused ones |
| nesting > 2 | early returns, `let … else`, let chains |
| more than 3 parameters | an input struct |
| unnamed magic numbers and strings | named constants; raw values only as `raw_status` |
| `slice[i]` without a proven bound next to it | `.get(i)`, `if let`, iterators |
| a 6+ adapter iterator chain | name a step or write a `for` |
| `collect()` into a `Vec` only to iterate again | collect once, at the end |
| `iter().find()` over a large collection in a hot path | a map |
| `Vec::new()` in a loop; clone instead of `mem::take` | reuse the buffer |
| `contains_key` + `insert` | `entry()` |

## G. Errors and logging

| Symptom | Do instead |
|---|---|
| `err.to_string()` / `format!("{e}")` into an external error | a stable boundary error with a code |
| a new external error outside the project's error module | add a variant where the project keeps them |
| an OS/FFI detail as an external error variant | the consumer cannot react → log it |
| `anyhow::Error` at a public boundary | convert into the boundary error |
| `?` letting an OS/FFI error escape as a contract | map: log inside, project error outside |
| `map_err(|_| ...)` dropping the cause | keep it as `#[source]` or log it |
| inline `log::warn!(…)` / `tracing::warn!` scattered | import the macros at the top |
| `error!("failed")` without context | identifiers, counts, operation; fields with tracing |
| `println!` / `eprintln!` / `dbg!` | logging (except CLI output and tests) |
| password, token, key, raw payload, full request in a log | counts, lengths, ids |
| the same error logged at every layer | log where handled |

## H. Panics

| Symptom | Do instead |
|---|---|
| `unwrap()`/`expect()` on input, I/O, FFI, channel, lock, shared state | `let … else` + log + project error |
| `panic!` / `todo!` / `unimplemented!` / reachable `unreachable!` in production | handled error or a safe default with a log |
| `let _ = risky();` where failure matters | handle it; `let _ =` only for provably irrelevant results, with a reason |
| a panic can cross FFI / a window procedure / a C callback | `catch_unwind` at the boundary |
| `&s[a..b]` on input-derived offsets | `s.get(a..b)` |
| arithmetic on input sizes without `checked_*` | checked arithmetic |
| `rx.await.unwrap()` on a oneshot | `rx.await.map_err(|_| Error::ResultLost)` |

## I. Ownership and allocations

| Symptom | Do instead |
|---|---|
| many `.clone()`s, especially `String`/`Vec`/`Arc` in a loop | pass `&T`; clone at ownership/thread boundaries |
| `cache.lock().clone()` - cloning a collection under a lock | take what you need inside a short scope |
| `String`/`PathBuf`/`Vec<T>` parameters | `&str` / `&Path` / `&[T]` |
| `.to_string()` / `.clone()` only to satisfy types | fix the signature |
| `Rc`/`RefCell` in multithreaded code | `Arc` + short lock or channels |
| `Arc<Mutex<…>>` where passing a value suffices | pass the value |
| `i64 as i32`, `usize as u32` unchecked | `try_from()` with handling |
| `Vec::with_capacity(untrusted_len)` | cap the length first |

## J. Async and locks

| Symptom | Do instead |
|---|---|
| a guard alive across `.await` | `let value = { state.lock().field.clone() };` before the await |
| a lock held across emit, FFI, I/O, dispatch, callbacks | release the guard first |
| two locks taken in different orders | one documented order, or never two |
| `tokio::sync::Mutex` by default | `std`/`parking_lot` for short sections; tokio's only across awaits |
| blocking calls (`std::fs`, `rusqlite`, `thread::sleep`, heavy CPU) on runtime workers | `spawn_blocking` / a dedicated thread |
| `block_on` inside async | await, or restructure |
| fire-and-forget `tokio::spawn` | `JoinSet` / `TaskTracker` / stored handle |
| unbounded channels | bounded with backpressure |
| non-cancel-safe futures (`read_exact`, `write_all`) in `select!` | hold the future across iterations or move out of `select!` |
| a callback/sender that may never answer | `oneshot` + `Drop` guarantee + timeout |
| a thread-affine API called from the wrong thread | dispatch to its thread; `Send` ≠ callable anywhere |
| `static mut` | atomics / `OnceLock` / `Mutex` |
| a second async runtime inside a framework that owns one | the framework's runtime |

## K. Unsafe and FFI

| Symptom | Do instead |
|---|---|
| `unsafe` without `// SAFETY:` per precondition | document each precondition and why it holds |
| twenty lines inside one `unsafe` | wrap only the operation |
| a safe `pub fn` whose input can violate an inner unsafe precondition | validate at runtime or make it `unsafe fn` with `# Safety` |
| `debug_assert!` as the safety check | a real check |
| raw pointers, `transmute`, pointer arithmetic in ordinary code | safe wrappers, `bytemuck`/`zerocopy`, `from_ne_bytes` |
| `CString::new(s)?.as_ptr()` in one expression | keep the `CString` in a variable for the call |
| `CStr::from_ptr` result kept after the foreign buffer may change | copy immediately |
| C enum transmuted into a Rust enum | integer + `TryFrom` |
| memory freed by a different allocator than the one that allocated it | pair the allocator and the free function |
| `Box::into_raw` user data never reclaimed, or reclaimed twice | reclaim exactly once after unregistering |
| `unsafe impl Send/Sync` without proof | a comment proving it, or remove |
| a resource released by paired calls that diverge on early return | a `Drop` wrapper |
| `i32`/`u64` guessed for C `long`/`int` | `core::ffi::c_long` / `c_int` |

## L. OS APIs

| Symptom | Do instead |
|---|---|
| ignored `BOOL` / `HRESULT` / `NTSTATUS` / `-1` | check, map, log with context |
| `GetLastError`/`errno` read after another call | read it immediately |
| `NULL` checked where the API returns `INVALID_HANDLE_VALUE` (or the reverse) | the sentinel of that function |
| a fixed `MAX_PATH`/`[u16; 260]` buffer | query the size; loop on `ERROR_INSUFFICIENT_BUFFER` |
| `cbSize` forgotten or computed with `as` from usize | `u32::try_from(size_of::<T>())` |
| `encode_wide()` without the terminating `0` | `.chain(std::iter::once(0))` |
| COM used without `CoInitializeEx` on that thread, or unbalanced | an RAII apartment guard |
| a lock or `RefCell` borrow held across `SendMessage`/`SetWindowPos`/`DestroyWindow` | release before; wndprocs are re-entrant |
| no `EINTR` retry / partial `write` treated as complete | loop; `write_all` |
| `sh -c`/`cmd /C` with interpolated input | `Command` with an argument list |
| untrusted arguments to `.bat`/`.cmd` | call the executable directly |
| `exists()` then open/create | open and inspect the handle; `create_new` |
| predictable temp file names | `tempfile` |
| macOS UI or AppKit call off the main thread | dispatch to the main thread |
| `CFRelease` of a `Get` result | Create/Copy rule; ownership wrappers |
| a denied OS permission treated as an empty result | detect denial, tell the user |

## M. Paths and OS strings

| Symptom | Do instead |
|---|---|
| `format!("{dir}/{name}")`, `push_str` | `dir.join(name)` |
| `split("/")`, `replace("\\", "/")`, `ends_with(".txt")` | `components()`, `parent()`, `file_name()`, `extension()` |
| `join` of an untrusted name | reject absolute and `..`, check canonical containment |
| `from_utf16_lossy` / `to_string_lossy` for data | `OsString::from_wide`; `.to_str()` with handling |
| `env::var` | `env::var_os` |
| `Path` ↔ `String` inside Rust logic | stay in `Path`/`OsStr` until the boundary |
| `==` on paths as "the same file" | lexical equality ≠ same file; `canonicalize` if needed |
| `starts_with` on path strings for containment | compare canonical path components |

## N. Cross-platform

| Symptom | Do instead |
|---|---|
| `#[cfg(target_os = …)]` scattered through a function body | move the platform part into the platform file |
| different signatures of one function per OS | one API, different implementations |
| copy-paste between platform branches | shared part into `common.rs` |
| a new OS handle wrapper written from scratch | check the shared platform layer first |
| silent emulation or `panic!` where the OS lacks the feature | explicit `NotAvailable` error or a logged no-op |
| a missing file for one OS, the build breaks there | a neutral entry point from the start |
| a new `cfg` layout instead of the project's existing ones | the closest existing layout |
| the decision based on one neighbor module | look at 2-3 different ones |

## O. Backend

| Symptom | Do instead |
|---|---|
| SQL built with `format!` | bound parameters; allow-listed identifiers |
| no body/collection/string size limits | limits before parsing |
| `serde_json::Value` passed into the domain | narrow DTO → validated domain type |
| authorization only "is logged in" | check access to the specific object |
| missing role/config means allowed | missing means deny |
| outbound call without timeouts | connect + total timeouts |
| retries of non-idempotent writes / without backoff and cap | idempotency keys, backoff, jitter, cap |
| a new `reqwest::Client` per request | one shared client |
| `danger_accept_invalid_certs(true)` outside tests | proper TLS |
| internal error text, SQL or paths in responses | stable code + safe message; details logged |
| a long transaction with network calls inside | short transactions, no external calls |
| config read with `env::var` all over the code | one typed config loaded at startup |
| model (LLM) output used without validation | parse into typed structs and validate like user input |
| an IPC command accepting arbitrary paths or shell commands | narrow commands, validated arguments, minimal capabilities |
| "changed" event emitted before the data is ready | emit after; one-line comment |

## P. Entropy: traces of earlier sessions

Checked over the whole touched module, not only your lines.

| Symptom | Do instead |
|---|---|
| the old path left next to the new one | delete the old one in this change |
| a "just in case" switch flag | delete |
| `#[allow(dead_code)]` on an orphaned helper | delete the code, not the warning |
| a function whose only occurrence is its definition | delete |
| the third almost identical block | extract now |
| two functions with one responsibility under different names | keep one, move the callers |
| two caches/stores of one state | one owner |
| a bug fix that grew the module by tens of lines | treat the cause, not the symptom |
| a "refactor" after which there are more lines | it did not simplify |
| a file over 400 lines | split by responsibility now |
