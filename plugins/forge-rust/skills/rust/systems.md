# Systems: unsafe, FFI and OS APIs

Read for any `unsafe`, `extern`, raw pointers, handles, file descriptors, COM, Win32, POSIX,
Core Foundation/Objective-C, processes, the filesystem and `cfg(target_os)` code. This is the
code where "it works" proves nothing: undefined behavior and leaked handles pass tests and
fail in production. **Every rule here is about evidence that the code is sound and that every
failure of the OS is handled.**

## Contents

1. Unsafe policy
2. The soundness checklist (every unsafe block)
3. Safe wrappers and RAII
4. FFI declarations, strings, ownership, callbacks, panics
5. Windows: Win32 and COM
6. Linux and POSIX
7. macOS
8. Buffers and integers at the ABI
9. Threads and affinity
10. Processes
11. Filesystem
12. Verification tools and tests

## 1. Unsafe policy

- `unsafe` exists for FFI, for OS calls without a safe wrapper, and for low-level data
  structures with a measured need. Never to silence the borrow checker or "for speed" without
  a benchmark.
- **Prefer a safe crate** that already wraps the API (`std`, `windows`, `rustix`, `nix`,
  `objc2`, `bytemuck`/`zerocopy` for byte casts) over writing new unsafe code - research.md.
- **Encapsulate**: unsafe lives in a small module behind a safe API whose invariants it
  enforces. Callers never see raw pointers or handles.
- **Soundness of safe functions**: a safe `pub fn` must be sound for *every* input safe code
  can pass. A `/// # Safety` note on a safe function shifts nothing - validate at runtime or
  mark it `unsafe fn`.
- `unsafe fn` has a `/// # Safety` section listing every precondition the caller must uphold;
  inside it, every unsafe operation is still in its own `unsafe {}` block
  (`unsafe_op_in_unsafe_fn = "deny"`).
- **Minimal blocks**: wrap the operation, not twenty lines around it; one unsafe operation per
  block when practical (clippy `multiple_unsafe_ops_per_block`).
- **`// SAFETY:` above every block**, one line per precondition of *the called API*, saying
  why it holds here (not "trust me", not a restatement):

  ```rust
  // SAFETY: `hwnd` is a live window owned by this thread (created in `new`, destroyed in Drop);
  // SAFETY: `rect` is a valid, aligned, writable RECT on our stack for the duration of the call.
  let ok = unsafe { GetClientRect(self.hwnd, &mut rect) };
  ```
- `debug_assert!` is not a safety check: it disappears in release. A check that safety
  depends on is a real `if`/`assert!`.
- `unsafe impl Send/Sync` needs a comment proving the type's data races are impossible
  (interior mutability guarded, the foreign API documented as thread-safe).

## 2. The soundness checklist (every unsafe block)

Go through every line for each block you write or review:

| Property | Question |
|---|---|
| validity | non-null, aligned for the type, dereferenceable for the whole size, initialized; valid bit patterns (`bool` 0/1, enum discriminants, `char` ranges, references never null) |
| bounds | pointer arithmetic stays inside one allocation (one-past-end allowed); lengths come from the source of truth, not from untrusted input |
| lifetime | the pointee outlives every use; no pointer to a temporary (`CString::new(s)?.as_ptr()` on one line dangles); no pointer kept after `Vec` reallocation |
| aliasing | no `&mut` coexisting with any other reference to the same data; mutation through `&` only inside `UnsafeCell` |
| provenance | pointers derived from real allocations; int→ptr only via `with_exposed_provenance`/`with_addr` pairs |
| initialization | `MaybeUninit` until fully written; `Vec::set_len` only after every slot up to the new length is initialized |
| drop | no double drop (`ptr::read` + original still dropped), no leak of resources the type owns, `mem::forget` only deliberate |
| layout | types crossing FFI or transmuted have `#[repr(C)]` / `#[repr(transparent)]` / a primitive repr; no `transmute` where `from_ne_bytes`, `cast`, `bytemuck` work |
| panic safety | if a callback, trait impl or allocation panics mid-way, are invariants still intact (no half-initialized state visible, no double free on unwind)? use a guard struct whose `Drop` restores state |
| threads | the data and the foreign API are used from the threads they allow (section 9) |
| foreign contract | every precondition from the API's documentation is met (sizes, flags, states, which call frees what) |

## 3. Safe wrappers and RAII

Every resource from a foreign API is owned by a type whose `Drop` releases it exactly once,
on every exit path - never a pair of calls that diverges at the first early `return`.

```rust
// windows-sys 0.59: HANDLE is *mut c_void
pub struct EventHandle(OwnedHandle);            // std closes it exactly once on drop

impl EventHandle {
    pub fn new() -> io::Result<Self> {
        // SAFETY: null security attributes and name are documented as valid arguments.
        let raw = unsafe { CreateEventW(ptr::null(), 1, 0, ptr::null()) };
        if raw.is_null() {
            return Err(io::Error::last_os_error()); // read before any other call
        }
        // SAFETY: `raw` is a fresh, valid event handle that nothing else owns.
        Ok(Self(unsafe { OwnedHandle::from_raw_handle(raw) }))
    }
}
```

- Use `std::os::windows::io::{OwnedHandle, BorrowedHandle}` and `std::os::fd::{OwnedFd,
  BorrowedFd}` before writing your own; the windows crate's COM interfaces release on drop.
- **Know the failure sentinel**: Win32 handle functions return either `NULL` or
  `INVALID_HANDLE_VALUE` (`CreateFileW`, `CreateToolhelp32Snapshot`) on failure - per function.
  `OwnedHandle` must never hold `INVALID_HANDLE_VALUE` from a failed call (there is
  `HandleOrInvalid`/`HandleOrNull` for conversion).
- Look in the project's shared platform layer for an existing wrapper first; a second module
  needing it moves it there.
- The raw value is exposed only through `AsRawHandle`/`as_raw()` for passing to other APIs,
  never stored by callers.
- A wrapper of a thread-affine resource is `!Send` (`PhantomData<*const ()>`); of an API
  documented thread-safe, it may be `Send`/`Sync` with the proof in a comment.
- Test the wrapper: dropped once (a counting fake or OS query), failure path returns `Err`.

## 4. FFI declarations, strings, ownership, callbacks, panics

**Declarations**
- Edition 2024: `unsafe extern "C" { ... }`; items you know are safe to call can be marked
  `safe fn` inside it. Exported symbols: `#[unsafe(no_mangle)] pub extern "C" fn`.
- Use `core::ffi::{c_int, c_char, c_void, c_ulong, ...}` - not `i32`/`u64` by guess (`long` is
  32-bit on Windows, 64-bit on Unix). `size_t` is `usize`.
- Structs `#[repr(C)]`; C enums cross as integers and are converted with `TryFrom`, never
  transmuted (an unknown value is UB in a Rust enum).
- Large headers: `bindgen` at build time or checked-in bindings with the version recorded;
  review the generated types for the functions you call.
- No variadic foreign calls unless unavoidable; arguments of variadic calls get the C default
  promotions.

**Strings**
- To C: `CString::new(s)` (fails on interior NUL - handle it), keep the `CString` alive in a
  named variable for the duration of the call; constants with `c"literal"`.
- From C: `CStr::from_ptr(p)` borrows - copy (`to_owned`, `to_str()?`) before the foreign
  side may free or reuse the buffer; check `p` for null first.
- Windows wide strings: section 5.

**Ownership across the boundary**
- Memory is freed by the allocator that allocated it: a buffer from `malloc`/`CoTaskMemAlloc`/
  `LocalAlloc`/`SysAllocString` goes back through `free`/`CoTaskMemFree`/`LocalFree`/
  `SysFreeString`; a `Box`/`Vec`/`CString` given to C comes back to Rust (`Box::from_raw`,
  `CString::from_raw`) to be freed - never mixed.
- Document for every pointer parameter and return: borrowed or owned, nullable or not, for
  how long.

**Callbacks**
- A trampoline `extern "C" fn(user_data: *mut c_void, ...)` recovers the Rust state from
  `user_data` (from `Box::into_raw` or a pointer to a pinned owner); the state is reclaimed
  **exactly once** (`Box::from_raw`) after the foreign side guarantees no more calls
  (unregister first, then free).
- Callbacks may arrive on other threads and re-entrantly (section 9): the state is `Sync` or
  confined; no locks or `RefCell` borrows held across calls into the foreign API.

**Panics never cross FFI**
- Every `extern "C"` function you export or pass as a callback wraps its body in
  `std::panic::catch_unwind` and converts a panic into an error code / default return plus a
  log line. (Since Rust 1.81 an unwind out of `extern "C"` aborts the process - better than
  UB, still a crash.) Use `extern "C-unwind"` only when the foreign side is documented to
  support unwinding.
- Window procedures, hooks, COM method implementations and signal-like callbacks follow the
  same rule.

## 5. Windows: Win32 and COM

- Crate: `windows` (typed, COM support, `Result`-returning bindings) or `windows-sys` (raw,
  light). Follow the project.
- **Check every result.** `BOOL` → the binding's `Result` / `.ok()`; `HRESULT` → `?` on
  `windows::core::Result`; handles → the per-function sentinel; `LSTATUS`/`NTSTATUS` → compare
  with `ERROR_SUCCESS`/`STATUS_SUCCESS`. Ignoring a return value is a finding.
- **`GetLastError` immediately**: read it right after the failing call, before any logging,
  allocation or other API call that may overwrite it (`io::Error::last_os_error()` does this).
- Some APIs signal failure by `0` that can also be a valid result (`GetWindowLongPtrW`,
  `SetWindowLongPtrW`): call `SetLastError(0)` before and check `GetLastError` after.
- **Wide strings**: pass `PCWSTR` from `w!("literal")`, `HSTRING`, or a `Vec<u16>` built as
  `os_str.encode_wide().chain(std::iter::once(0)).collect()` kept alive for the call. Read
  back with `OsString::from_wide(&buf[..len])` using the length the API returned - not
  `from_utf16_lossy`, not up to the buffer size.
- **Two-call buffer protocol**: query the size, allocate, call again - and loop when the size
  changed in between (`ERROR_INSUFFICIENT_BUFFER`, `ERROR_MORE_DATA`). Cap the loop.
- `cbSize`/`dwSize` fields set to `size_of::<T>() as u32` (via `u32::try_from` if computed).
- Long paths: avoid `MAX_PATH` buffers; use APIs that return the needed length.
- **COM**: `CoInitializeEx` on each thread that uses COM with the apartment the API needs,
  balanced with `CoUninitialize` (an RAII guard); interfaces are released by their `Drop`;
  never pass a COM pointer to another apartment without marshaling. UI Automation clients make
  calls from a dedicated non-UI thread (calls into your own UI thread deadlock).
- **Window procedures** are re-entrant: `SendMessage`, `SetWindowPos`, `DestroyWindow` can call
  back into your wndproc synchronously. Hold no lock or `RefCell` borrow across them; keep
  per-window state reachable from `GWLP_USERDATA` and freed on `WM_NCDESTROY`.
- DPI awareness declared once (manifest or `SetProcessDpiAwarenessContext` at startup), and
  coordinates converted consistently.
- Least privilege: no elevation unless the feature requires it; respect UIPI (input to higher
  integrity windows fails by design - handle, do not work around).

## 6. Linux and POSIX

- `-1` + `errno` → `io::Error::last_os_error()` immediately. Prefer `rustix`/`nix`, which return
  `Result`.
- `EINTR`: retry interrupted calls (`read`, `write`, `waitpid`, `poll`) unless the wrapper
  does; `EAGAIN`/`EWOULDBLOCK` on non-blocking fds is not an error.
- Partial I/O: `write` may write less than asked - loop (`write_all`) and handle `0`.
- File descriptors: `OwnedFd`, `O_CLOEXEC` (std sets it by default; raw `open` must pass it),
  closed exactly once; never `close` an fd you only borrowed.
- Signals: handlers may call only async-signal-safe functions - use `signal-hook` or
  `tokio::signal` instead of writing handlers.
- `fork` in a multithreaded process: only async-signal-safe calls until `exec` - use
  `std::process::Command` instead.
- Parsing `/proc`, `/sys` and command output: formats vary by kernel and distro; parse
  defensively and treat missing fields as "unknown", not a panic.
- Desktop Linux: X11 and Wayland differ (global input, window positions, screen capture are
  restricted on Wayland - use portals via `ashpd`/D-Bus `zbus`); detect and degrade explicitly.

## 7. macOS

- AppKit/UIKit and most UI APIs are **main-thread only**: dispatch to the main queue; assert
  in debug (`MainThreadMarker` in `objc2`).
- Core Foundation ownership: functions with `Create`/`Copy` in the name return +1 (you
  release), `Get` returns +0 (you retain if you keep it). Use wrappers (`objc2-core-foundation`,
  `core-foundation`) that encode this; never `CFRelease` a `Get` result.
- Objective-C: `objc2` `Retained<T>` for ownership; autorelease pools around loops on
  background threads that create Objective-C objects.
- Permissions (TCC: Accessibility, Screen Recording, Input Monitoring, Automation): check the
  status before use, request explicitly, and handle denial as a normal outcome with a message
  to the user - APIs often fail silently or return empty data when not permitted.
- Hardened runtime and sandbox entitlements are part of the contract; a feature needing a new
  entitlement is a decision for the user.

## 8. Buffers and integers at the ABI

- Buffers for the OS to fill: `Vec::with_capacity(n)` + `spare_capacity_mut()` /
  `MaybeUninit`, then `set_len(written)` with the count **the API reported**; or a zeroed
  `vec![0; n]` when simplicity beats the cost.
- Lengths and counts cross as the ABI type: `u32::try_from(buf.len())` - an `as u32` on a
  4 GiB+ buffer truncates silently.
- Never trust a length that came from the other side of a trust boundary to size an
  allocation or index - cap it.
- Struct versioning fields (`cbSize`, `version`) set exactly; zero-initialize structs the API
  expects zeroed (`Default` from the bindings or `mem::zeroed` where all-zero is valid).

## 9. Threads and affinity

`Send` does not prove a call is legal from any thread: thread affinity of foreign APIs is not
in the type system.
- UI APIs: the thread that created the window/context (Win32 windows, AppKit main thread,
  GTK main loop, webview/CEF UI threads) - dispatch to it (`post to UI thread` helpers, a
  channel to the UI loop) and model the completion explicitly (async.md: `oneshot` +
  drop-guarantee).
- Thread-local OS objects (HDC, GL/D3D contexts, COM apartments) never cross threads.
- Callbacks from the OS may arrive on arbitrary threads and re-entrantly; document the thread
  in one comment line where the callback is registered.

## 10. Processes

- `std::process::Command` with an argument list - **never** `sh -c`/`cmd /C` with interpolated
  input (CWE-78). Arguments that start with `-` from users go after `--`.
- Windows batch files (`.bat`/`.cmd`) re-parse arguments: never pass untrusted arguments to
  them (CVE-2024-24576 class); call executables directly.
- For privileged or security-relevant launches, resolve the executable to an absolute path
  you control (no `PATH` lookup), and set a minimal environment (`env_clear` + explicit vars).
- Drain stdout/stderr (`output()` or reader threads) - a full pipe buffer deadlocks the child.
- Always `wait` (no zombies); timeouts with kill on expiry; kill-on-drop for helpers whose
  lifetime is tied to an owner.
- Exit status checked (`status.success()`), stderr captured for the log (redacted).

## 11. Filesystem

- **TOCTOU**: do not `exists()`/`metadata()` and then open - open, then inspect the opened
  file (`file.metadata()`); create exclusively with `File::create_new` / `OpenOptions::
  create_new(true)`.
- **Temp files**: `tempfile` (random names, restrictive permissions, cleanup on drop); never
  predictable names in shared temp directories.
- **Atomic replace**: write a temp file in the same directory, `sync_all`, then rename over
  the target (`NamedTempFile::persist`).
- **Untrusted paths** (from users, archives, IPC): reject absolute paths and `..` components
  before `join` (join with an absolute path replaces the base); after resolving, check the
  canonical path `starts_with` the canonical root; extracting archives checks every entry
  (zip-slip).
- Symlinks: privileged operations use `symlink_metadata` and refuse to follow links they did
  not create.
- Secrets on disk: create with restrictive permissions (`0o600` via `OpenOptionsExt::mode` on
  Unix; ACLs/`%APPDATA%` per user on Windows) - prefer the OS keychain.
- Windows quirks: case-insensitive names, reserved device names (`CON`, `NUL`, `COM1`),
  trailing dots and spaces stripped, alternate data streams (`name:stream`), `\\?\` prefixes
  from `canonicalize`.

## 12. Verification tools and tests

| Tool | For |
|---|---|
| `cargo +nightly miri test` | UB in pure-Rust unsafe code (aliasing, provenance, uninit, OOB); not for real FFI calls |
| AddressSanitizer / ThreadSanitizer (`RUSTFLAGS=-Zsanitizer=address`, nightly) | FFI-heavy code, memory errors and races across the boundary |
| `cargo careful` | std debug assertions on otherwise release-like builds |
| `loom` | lock-free and custom synchronization (async.md) |
| `cargo fuzz` / `bolero` | parsers and decoders of untrusted bytes; seed with edge cases |
| `cargo geiger` | how much unsafe the dependency tree brings |
| clippy `undocumented_unsafe_blocks`, `multiple_unsafe_ops_per_block`, `ptr_as_ptr`, `cast_ptr_alignment` | review aids |

Tests for systems code:
- Unit-test the pure parts (conversions, buffer protocols over fake data, error mapping).
- Wrappers: drop called exactly once, failure path returns the error, invalid sentinel never
  stored.
- Error paths of OS calls simulated through a seam (a small trait or function pointer at the
  module boundary) where cheap; otherwise state the untested path in the handoff.
- Platform integration tests under `#[cfg(target_os = ...)]` and `#[ignore = "needs a desktop
  session"]` when they need a real environment; say in the handoff which ran.
