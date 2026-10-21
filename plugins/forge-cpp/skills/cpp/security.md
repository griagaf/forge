# C++ security

The forge `security` methodology applies; this file adds the C++ bug classes. In C++ a memory
error reachable from input is usually code execution, not a crash.

## Memory safety

- **Bounds**: every index and offset derived from external data is checked before use, against
  the actual buffer size; `at()` or explicit checks on untrusted paths, `std::span` with sizes
  instead of pointer + length pairs.
- **Integer overflow before allocation or bounds checks**: `offset + len`, `count * size` with
  untrusted values - check with `__builtin_add_overflow`/`std::ckd_add` (C++26) or compare
  against limits first; signed overflow is undefined behavior.
- **Lifetime**: dangling references, `string_view`, `span`, iterators after container
  mutation, lambdas capturing locals or `this` that outlive them, use after `std::move`.
- **Uninitialized reads**: initialize every variable and struct member; value-initialize
  buffers that are read before full writes.
- **C APIs**: no `strcpy`, `strcat`, `sprintf`, `gets`, `scanf("%s")`; `snprintf` with checked
  results; `memcpy` sizes from the destination, never the source length alone.
- **Format strings**: never pass untrusted data as the format argument.
- **Type confusion**: no C-style casts between unrelated types; `static_cast`/`std::bit_cast`;
  `reinterpret_cast` only at documented ABI boundaries.

## Resources and DoS

- Allocation sizes and loop counts from input are capped; recursion on untrusted structures is
  depth-limited; decompression has an output cap.
- File descriptors, handles and locks are RAII-owned; release on every path, including
  exceptions.

## Concurrency

- Data races are undefined behavior: every shared mutable object has one guard; atomics with
  the right ordering; no double-checked locking without atomics.

## Processes, files, input

- No `system()`/`popen()` with interpolated input; `posix_spawn`/`CreateProcessW` with an
  argument vector and an absolute executable path for privileged launches.
- Paths from input: reject `..` and absolute paths before joining; check canonical containment;
  open then inspect (no TOCTOU); `O_NOFOLLOW`/`O_CLOEXEC` where it matters.
- Every OS call's return value and `errno`/`GetLastError` checked immediately.

## Secrets and crypto

- Secrets wiped with a non-elidable function (`explicit_bzero`, `SecureZeroMemory`,
  `OPENSSL_cleanse`), never `memset` the compiler may remove; compared in constant time
  (`CRYPTO_memcmp`).
- Crypto only through vetted libraries (OpenSSL/BoringSSL, libsodium); randomness from the OS
  CSPRNG (`getrandom`, `BCryptGenRandom`), never `rand()`.

## Hardening and tooling

- Build flags where the project allows: `-Wall -Wextra -Werror` on new code,
  `-D_FORTIFY_SOURCE=3`, `-fstack-protector-strong`, `-fPIE -pie`, `-D_GLIBCXX_ASSERTIONS`
  (or libc++ hardening modes) in debug and CI; `/W4 /sdl /guard:cf` on MSVC.
- Sanitizers in CI: AddressSanitizer + UndefinedBehaviorSanitizer for tests, ThreadSanitizer
  for concurrent code, MemorySanitizer where supported.
- Fuzzing for parsers (libFuzzer/AFL++) seeded with the edge cases.
- Static analysis: clang-tidy (`bugprone-*`, `cert-*`, `cppcoreguidelines-*` selected),
  CodeQL/Semgrep for audits. Trail of Bits `c-review` for a deep audit (forge deep mode:
  `review.external`).
