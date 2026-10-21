# Rust security

The forge `security` methodology (threat model, classes by CWE, insecure defaults, severity,
verification) applies; this file adds what is specific to Rust. Memory safety does not make a
program secure: most real Rust advisories are panics and resource exhaustion reachable from
input, unsound `unsafe` behind safe APIs, and logic bugs at trust boundaries.

## Contents

1. Panics reachable from input (DoS)
2. Resource exhaustion and stack overflow
3. Integer arithmetic and casts
4. Lossy conversions
5. Swallowed errors
6. Comparisons
7. Secrets in memory
8. Randomness and crypto
9. Deserialization
10. The unsafe surface
11. Paths, processes, IPC
12. Supply chain
13. Deep audits

## 1. Panics reachable from input (DoS)

A panic on a request thread kills the request; in a worker, the task; in `main`, a callback
across FFI or with `panic = "abort"` (common in release profiles), **the process**. Hunt for
these on every path from untrusted input:

- `unwrap()`/`expect()` on parsing, lookups, conversions, channels, locks.
- Indexing `v[i]`, slicing `&s[a..b]` with input-derived bounds - including **`str` slicing at
  a byte offset that is not a char boundary** (panics on multibyte text).
- Division or remainder by an input-derived zero; `checked_div`.
- Overflow in debug builds (and silent wrap in release).
- `RefCell` double borrow reachable through re-entrant callbacks.
- `assert!`/`unreachable!` whose condition depends on input.
- `Duration`/`Instant` arithmetic with input values (`Instant + huge` panics) - `checked_add`.

Fix: `get()`, `checked_*`, `split_at_checked`, `str::get(a..b)`, `char_indices`, typed errors.

## 2. Resource exhaustion and stack overflow

- **Allocation sized by input**: `Vec::with_capacity(header.len)`, `vec![0; n]`,
  `String::with_capacity` with a length from the wire - cap it against a limit and against the
  remaining input size.
- **Unbounded reads**: `read_to_end`/`read_to_string` on network or user files - use
  `take(limit)`; decompression with an output cap (zip/gzip bombs).
- **Unbounded collections** keyed by input (caches, maps of sessions) - bounded size or TTL.
- **Recursion depth**: recursive parsers and custom recursive `Deserialize` without a depth
  limit; formats whose deserializers do not limit depth by default; recursive `Display`/
  `Debug`/`Serialize` over attacker-shaped trees; **recursive `Drop`** of long `Box` chains
  (linked lists, deep ASTs) - a stack overflow is an abort, not a catchable panic. Use explicit
  stacks/loops and depth limits.
- `HashMap` with attacker-chosen keys: std's default hasher resists HashDoS; do not swap in a
  non-keyed fast hasher (FxHash) for untrusted keys.
- Regex: the `regex` crate is linear-time, but compile untrusted patterns with size limits
  (`RegexBuilder::size_limit`) or not at all.

## 3. Integer arithmetic and casts

- Sizes, offsets and counts from input: `checked_add`/`checked_mul` before allocating or
  indexing (`offset + len` overflow bypasses bounds checks).
- `as` truncates (`u64 as u32`), wraps sign (`-1i32 as u32`), saturates floats (`f64::NAN as
  u64 == 0`) - use `try_from` where the value matters.
- Signed/unsigned comparisons after casts change results; keep one type per quantity
  (newtypes help).
- Money and quantities never in floats.

## 4. Lossy conversions

`to_string_lossy()`, `String::from_utf8_lossy()`, `from_utf16_lossy()` replace bytes with
U+FFFD: two different paths or names can collide after conversion, and data written back is
corrupted. Lossy forms only for display and logs; data paths use `to_str()` with handling or
stay in `OsStr`/`Path`/bytes.

## 5. Swallowed errors

- `let _ = write_or_send();` and `.ok();` on operations whose failure matters (writes, sync,
  security checks).
- `BufWriter` dropped without `flush()`: write errors at drop are silently ignored - call
  `flush()` (or `into_inner()`) and handle the result.
- `File` closed by drop ignores close errors; for durability call `sync_all()` and check it.
- `Result` of a spawned task's `JoinHandle` never awaited.
- `unwrap_or_default()` on a security decision (a missing permission becomes the default).

## 6. Comparisons

- Secrets, tokens, MACs, password hashes compared with `==` leak timing: use
  `subtle::ConstantTimeEq` or the crypto crate's verify function.
- Security decisions on strings: normalize first (case for hostnames and Windows paths,
  Unicode normalization for usernames) or compare canonical typed values; `starts_with` on
  strings for path containment is wrong (`/data/user1` vs `/data/user10`) - compare components
  of canonical paths.

## 7. Secrets in memory

- `secrecy::SecretString`/`SecretBox` (no `Debug`/`Display` leak, explicit `expose_secret()`),
  `zeroize` on drop for keys and passwords.
- No `#[derive(Debug, Clone, Serialize)]` on structs holding secrets unless the field type
  redacts; every clone is another copy zeroize will not reach; `String` growth reallocates and
  leaves copies - pre-size or use the secret types.
- Secrets never in logs, error messages, panic messages, metrics labels or URLs.

## 8. Randomness and crypto

- Tokens, keys, nonces, salts: `getrandom` or `rand::rngs::OsRng`; never `SmallRng`,
  `fastrand`, seeded RNGs or time-based values.
- Crypto through vetted crates: `rustls` for TLS, `ring` or RustCrypto AEADs (`aes-gcm`,
  `chacha20poly1305`), `argon2` for passwords, `ed25519-dalek`/`p256` for signatures. Nonces
  unique per key; keys separate per purpose. Never a custom protocol or mode.
- Certificate validation never disabled outside tests (`danger_accept_invalid_certs` is a
  finding).

## 9. Deserialization

- Untrusted input deserializes into **narrow DTOs**, then converts into validated domain types
  (backend.md). No `serde_json::Value` flowing into logic.
- `#[serde(untagged)]` enums accept whichever variant fits first - an attacker can pick the
  variant; prefer tagged enums at trust boundaries.
- `#[serde(default)]` on a security-relevant field turns "missing" into "allowed" - make such
  fields required.
- Binary formats (`bincode`, `postcard`, custom): set size limits; validate lengths before
  allocating.
- Deserializing into types with invariants bypasses their constructors - use
  `#[serde(try_from = "Raw")]` so the validating constructor runs.

## 10. The unsafe surface

For a review or an audit of a crate with `unsafe`:
1. **Map it**: every `unsafe` block, `unsafe fn`, `unsafe impl`, `extern` block, raw-pointer
   type, `transmute`, `from_raw*`, `get_unchecked`, `set_len`, `MaybeUninit::assume_init`.
2. For each block, find the smallest enclosing function and every **public safe function that
   reaches it**; check that no input reachable from safe code can violate the block's
   preconditions (systems.md, section 2). A safe API that can trigger UB is unsound regardless
   of documentation - the finding is on the safe function.
3. `unsafe impl Send/Sync`: is every field's interior mutability synchronized? Are generic
   parameters bounded (`T: Send`)?
4. Generic code inside unsafe calling user trait impls (`Ord`, `Hash`, `Iterator`, `Drop`):
   a hostile or panicking impl must not break soundness.
5. FFI: string lifetimes, ownership/allocator pairing, panics across the boundary, `repr(C)`
   layouts, enum discriminants from foreign data (systems.md, section 4).

## 11. Paths, processes, IPC

- Path traversal through `Path::join` with untrusted segments (absolute paths replace the
  base, `..` escapes): systems.md, section 11.
- Command injection and argument injection: systems.md, section 10.
- IPC/Tauri commands are an attack surface from a possibly compromised renderer: backend.md,
  section 12.
- TOCTOU on the filesystem: systems.md, section 11.

## 12. Supply chain

- `cargo deny check` (advisories, licenses, bans, sources) or `cargo audit` in the gates; a new
  advisory is a finding with the affected path.
- New crates: research.md evaluation; `build.rs` and proc-macros execute at build time on
  developer and CI machines - read them for small or unknown crates.
- `git`/`path` dependencies and `[patch]` sections bypass the registry - justify each.
- Feature unification: enabling a feature anywhere enables it for every user of the crate in
  the build (an `unsafe`/`danger` feature leaks into others).
- Binaries commit `Cargo.lock`; CI builds with `--locked`.
- `cargo vet` or a review policy for organizations that need it.

## 13. Deep audits

For a full Rust security audit (unsafe soundness, panic-DoS, recursion-DoS, concurrency,
FFI, async cancellation) the Trail of Bits `rust-review` skill (`/plugin marketplace add
trailofbits/skills`) runs dedicated, verified passes per bug class; `zeroize-audit` checks
secret wiping. In forge deep mode they run as external auditors when listed in
`review.external`.
