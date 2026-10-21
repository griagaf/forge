# Research in Rust: the existing solution first

The forge `research` methodology applies (current solution → precedent → outside → options →
decision record). This file adds the Rust sources and searches. Run it before the first line
of code, including one-line fixes.

## Contents

- In the repository
- What is already in Cargo
- Outside: std, crates, OS docs
- Evaluating a crate
- De-facto choices
- Platform research
- Inventory

## In the repository

Read **whole files**: the target, `mod.rs`/`lib.rs` of its module and parent, every caller,
the project's error and logging modules, 2-3 different neighbors (the closest analog, one that
solved a similar boundary differently, the shared infrastructure/platform layer).

| Search | Pattern | Catches |
|---|---|---|
| the verb of the task | `rg "fn \w*(resize\|retry\|parse_)" --type rust` | the function exists under another name |
| the key external call | `rg "SetWindowPos\|CoCreateInstance\|sqlx::query"` | the platform/DB piece is already written |
| the type you operate on | `rg "impl .*for Rect\|fn .*Rect"` | conversions and helpers exist |
| the constant or literal | `rg "0x636D\|WM_MOVE\|MAX_.*BYTES"` | the value already has a name |
| the error you want to add | `rg "#\[error\(" <crate>/src` | a fitting variant exists |
| release of a handle | `rg "impl Drop for\|CloseHandle\|OwnedHandle"` | an RAII wrapper exists |
| two calls from your plan | `rg -l "a_call" \| xargs rg -l "b_call"` | a ready block |
| dead code after the change | `rg "fn_name" --type rust` (one hit = definition) | delete it |
| silenced warnings | `rg "allow\(dead_code\)\|allow\(unused"` | orphans to delete |

Use the code graph first when the project has one (`graphify explain`, `graphify affected`).
`cargo check` warnings after the change list orphaned items.

## What is already in Cargo

Before adding anything:
- `Cargo.toml` of the crate and `[workspace.dependencies]`: the crate may already be there.
- `cargo tree -e features -i <crate>`: the needed function may sit behind a feature of a
  dependency you already have (enabling a feature is cheaper than a new crate).
- `cargo tree -d`: duplicate versions you might be about to add a third of.
- `Cargo.lock` shows transitive crates already compiled - using one of them directly is
  cheaper, but add it explicitly to `[dependencies]` (never rely on transitive availability).

## Outside: std, crates, OS docs

In this order:
1. **std / core / alloc** - often enough: `std::fs::File::create_new`, `std::io::IsTerminal`,
   `std::sync::{OnceLock, LazyLock}`, `std::thread::scope`, `std::os::windows::io::OwnedHandle`,
   `std::os::fd::OwnedFd`, `std::process::Command`, `std::path`, `str::split_once`,
   `slice::chunks_exact`, `slice::as_chunks`, `u32::from_le_bytes`.
2. **Official docs** of the API you call: docs.rs for crates (the version in `Cargo.lock`),
   Microsoft Learn for Win32/COM (Return value, Remarks, Requirements, thread notes),
   man7.org / POSIX for Linux and Unix (RETURN VALUE, ERRORS, NOTES, async-signal-safety),
   Apple developer docs (main-thread requirements, ownership rules of Core Foundation:
   Create/Copy = you own it, Get = you do not), freedesktop.org specs for desktop Linux.
3. **Mature crates** - evaluated below.
4. **Known pitfalls**: RustSec advisories (`cargo audit`, rustsec.org), the crate's issue
   tracker for the exact behavior, CVEs of the OS API, the Rust reference/nomicon for unsafe
   rules.
5. Blog posts and answers only as pointers to 1-4.

## Evaluating a crate

| Criterion | How to check |
|---|---|
| fit | does its API match the problem without adapters on adapters? |
| maintenance | last release, commit activity, open soundness issues, maintainers count |
| advisories | `cargo audit` / rustsec.org history; how fast past ones were fixed |
| unsafe | `cargo geiger` or reading: how much `unsafe`, is it documented with `SAFETY` comments, tested under miri |
| weight | `cargo tree -p <crate>` transitive count, proc-macros, build scripts, compile time |
| MSRV | `rust-version` ≤ the project's toolchain |
| license | compatible; `cargo deny check licenses` if configured |
| API quality | typed errors, no global state, `Send`/`Sync` where needed, async runtime agnostic or matches ours |
| adoption | downloads and reverse dependencies on crates.io/lib.rs; blessed.rs lists de-facto choices |

A `build.rs` or proc-macro runs code at build time - read it for a small or new crate.
Prefer crates the ecosystem already converged on over a newer one with a nicer README.

## De-facto choices

Defaults when the project has none - always prefer what the project already uses:

| Need | Usual choice |
|---|---|
| serialization | `serde` + `serde_json` / `toml` |
| errors | `thiserror` (libs), `anyhow` (binaries) |
| logging/tracing | `tracing` + `tracing-subscriber` (or `log` if the project uses it) |
| async runtime | `tokio` |
| HTTP server | `axum` on `tower`/`hyper` |
| HTTP client | `reqwest` with `rustls` |
| SQL | `sqlx` (async, checked queries) or `rusqlite` (sync SQLite) |
| CLI | `clap` (derive) |
| time | `time`, `chrono` or `jiff` - whichever the project uses; never hand-rolled date math |
| ids | `uuid` |
| regex | `regex` (linear time; no backtracking blow-ups) |
| data parallelism | `rayon` |
| channels/concurrency utils | `tokio::sync`, `crossbeam-channel` for sync code |
| temp files | `tempfile` |
| directory walk | `walkdir` / `ignore` |
| user dirs | `directories` / `dirs` |
| Windows API | `windows` (safe-ish, COM) or `windows-sys` (raw, light) |
| Unix syscalls | `rustix` (safe wrappers) or `nix`; `libc` for raw |
| macOS / Objective-C | `objc2` family |
| secrets in memory | `secrecy`, `zeroize` |
| crypto / TLS | `rustls`, `ring`, RustCrypto crates (`aes-gcm`, `sha2`), `argon2` for passwords |
| testing | `proptest`, `insta`, `rstest`, `criterion` (benches), `cargo-fuzz` |

## Platform research

Three questions before the first line of platform code:
1. Which OS are supported now, which later? Unsupported is an explicit error or a logged
   no-op, never a missing file that breaks another OS's build.
2. Is the signature of the platform-neutral function identical on all of them?
3. Where does shared logic live - the module's `common.rs` or the shared platform layer?
   Copy-paste between platform branches means the common part was not extracted.

For each OS API you will call, note from its docs: success and failure signaling, the error
retrieval call (`GetLastError` / `errno` / `HRESULT` / `NSError`), who frees returned memory
and with which function, thread or apartment requirements, string encoding, buffer-size
protocol, minimum OS version, and documented quirks. These notes go to the plan and become
`// SAFETY:` lines and tests.

## Inventory

3-6 lines in the reply or the plan, never in code:

```
Reuse:      window::zorder::reposition - instead of my own overlay ordering
Not a fit:  sync::apply_rect (driven by UI events; WM_MOVE never reaches it)
Duplicate:  catch_unwind wrapper around window procedures - 2 occurrences, tolerated
Remove:     corner_mask::probe entirely, the measurement is done
Leave:      overlay.rs holds a lock across SetWindowPos - outside the task, told the user
```

Nothing to say on a line → say so. Silence instead of an inventory reads as "no research".
