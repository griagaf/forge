# Async and concurrency

Read for `async`, tokio, threads, locks, atomics, channels and callbacks that arrive on other
threads. Bugs here are timing-dependent: they pass tests and deadlock in production. Design
them away instead of testing them away.

## Contents

1. Choose the model
2. Blocking inside async
3. Locks
4. Alternatives to shared mutable state
5. Channels
6. Cancellation
7. Structured concurrency
8. Completion of callback APIs
9. Thread-affine APIs
10. Atomics
11. Global state
12. Send, Sync, 'static
13. Runtimes
14. Testing concurrent code

## 1. Choose the model

- The domain stays synchronous and pure where it can; async lives in adapters and
  orchestration (architecture.md). An `async fn` that never awaits is noise.
- I/O-bound concurrency → async (tokio). CPU-bound parallelism → `rayon` or dedicated
  threads. A few long-lived workers → `std::thread` with channels is fine.
- `std::thread::scope` for borrowing data into short-lived threads without `Arc`.

## 2. Blocking inside async

A runtime worker blocked is every task on it stalled. Blocking includes: `std::fs`, sync DB
drivers (`rusqlite`), `std::thread::sleep`, CPU work longer than ~100 µs without an await,
contended `std::sync` locks, synchronous HTTP, many FFI calls.

- `tokio::task::spawn_blocking` for bounded blocking work; a dedicated thread for long-lived
  blocking loops; `tokio::fs` for occasional file I/O.
- Never `block_on` (or `Handle::block_on`, `futures::executor::block_on`) inside async code -
  it deadlocks or panics.

## 3. Locks

**Never hold a guard across `.await`, I/O, FFI, a callback, event emission or a dispatch to
another thread.** Take or replace what you need, drop the guard, then act:

```rust
let g = state.lock(); do_async(&g).await;                              // ❌ guard lives across await
let snapshot = { state.lock().needed_field().clone() }; do_async(&snapshot).await;   // ✅
let resolver = RESOLVER.lock().take();     // take the value out, lock released at `;`
```

Choosing the lock:
- `std::sync::Mutex` - the default for short synchronous critical sections, also inside async
  code as long as the guard never crosses an await. Decide the poisoning policy once (style.md).
- `parking_lot::Mutex` - if the project uses it (no poisoning, smaller, `const` construction).
- `tokio::sync::Mutex` - only when a guard **must** span an await (rare; usually restructure or
  use an actor). It is slower and still deadlocks on lock-order cycles.
- `RwLock` only for read-heavy data with measurable contention; writers can starve.

Rules:
- Short: no allocation-heavy work, logging of large values or cloning collections under a lock.
- **Lock order** is documented (one line) when two locks can be held together; always the same
  order everywhere (ABBA deadlock otherwise). Prefer never holding two.
- No re-entry: `std::sync::Mutex` deadlocks (or panics) when the same thread locks it twice -
  watch for callbacks and re-entrant APIs (window procedures, observers) that call back into
  code that locks.
- Edition 2021 `if let Some(x) = mutex.lock().get() { } else { mutex.lock() }` keeps the first
  guard alive in `else` (deadlock); edition 2024 fixed it - know which edition the crate uses.
- Clippy `await_holding_lock` and `await_holding_refcell_ref` catch the common cases.

## 4. Alternatives to shared mutable state

Prefer, in order:
1. **Ownership by one task (actor)**: the task owns the state, others send requests on an
   `mpsc` channel with a `oneshot` for the reply. No locks, natural backpressure, ordered
   updates.
2. **Message passing** of values instead of sharing (`Arc<Mutex<T>>` where a channel or a
   moved value suffices is contention for nothing).
3. **Atomics** for a counter or a flag.
4. `arc-swap` / `tokio::sync::watch` for read-mostly values replaced as a whole (config,
   snapshots).
5. A lock, kept short, as above.

## 5. Channels

| Need | Channel |
|---|---|
| many producers, one consumer, work items | `tokio::sync::mpsc` (bounded) |
| one reply to one request | `tokio::sync::oneshot` |
| the latest value, many readers | `tokio::sync::watch` |
| every message to every subscriber | `tokio::sync::broadcast` (handle `Lagged`) |
| sync code | `std::sync::mpsc` / `crossbeam-channel` |

- **Bounded** by default; `unbounded_channel` only with a proof the producer is bounded.
- A send error means the receiver is gone - that is the shutdown path, handle it (stop the
  loop), do not `unwrap`.
- `recv() == None` means all senders dropped - the loop ends cleanly.

## 6. Cancellation

A future can be dropped at any `.await` (timeouts, `select!`, task abort, the caller going
away). Code between awaits must leave state consistent at every await point.

- **Cancel-safety in `select!`**: a branch whose future is dropped when another wins must not
  lose data. `mpsc::Receiver::recv`, `TcpListener::accept`, `sleep` are cancel-safe;
  `read_exact`, `read_to_end`, `write_all`, buffered framing reads are not - keep them out of
  `select!` or hold the future across iterations (`tokio::pin!` + `&mut fut`).
- State mutated before an await and "completed" after it needs a guard that restores or
  finishes it on drop.
- `select!` is randomly fair; `biased;` for deterministic priority (shutdown first).
- `tokio::time::timeout` around anything that waits on the outside world.
- Cooperative cancellation for long jobs: `tokio_util::sync::CancellationToken` checked at
  safe points, passed down explicitly.

## 7. Structured concurrency

- Every spawned task has an owner that awaits or aborts it: `JoinSet` for a group,
  `TaskTracker` + `CancellationToken` for services, a stored `JoinHandle` (or an abort-on-drop
  wrapper) for one task. Fire-and-forget `tokio::spawn` hides panics and errors.
- Check `JoinError::is_panic()` and propagate or log it; a task's `Result` is handled, not
  dropped.
- Shutdown order: signal cancel → stop accepting → await tasks with a deadline → abort the
  rest → release resources.

## 8. Completion of callback APIs

When a foreign or thread-affine API reports completion through a callback, model every
outcome explicitly: success, failure to start, **empty result** (some APIs never call the
callback when there is nothing), cancellation, the callback object dropped without a call,
application shutdown.

```rust
struct Collector { entries: Vec<Entry>, reply: Option<oneshot::Sender<Vec<Entry>>> }

impl Drop for Collector {
    // The API never calls `visit` on an empty store: answer on drop so the caller never hangs.
    fn drop(&mut self) {
        if let Some(reply) = self.reply.take() {
            let _ = reply.send(std::mem::take(&mut self.entries)); // receiver may be gone
        }
    }
}

let (tx, rx) = oneshot::channel();
post_to_ui_thread(move || api.visit_all(Collector { entries: Vec::new(), reply: Some(tx) }));
let entries = rx.await.map_err(|_| Error::ResultLost)?;   // typed error, never unwrap
```

- `oneshot` for one terminal answer; the sender lives exactly as long as needed.
- Ownership moves into the closure only right before the move (`to_owned()` there), the API
  takes `&str`.
- A timeout around `rx.await` when the foreign side might never answer.

## 9. Thread-affine APIs

`Send` does not mean "callable from any thread". UI toolkits, webview/CEF UI threads, COM
STAs, AppKit and Win32 windows require their thread: dispatch work to it (the project's
"post to UI thread" helper, an event-loop proxy) and bring the result back with a `oneshot`.
Document the binding in one comment line at the API boundary (systems.md, section 9).

## 10. Atomics

- `Relaxed` for independent counters and statistics; `Release` on the store that publishes
  data + `Acquire` on the load that consumes it; `SeqCst` only when reasoning needs a total
  order (and then say why).
- Check-then-act with atomics is a race: use `compare_exchange`/`fetch_update`.
- Do not build lock-free data structures without `loom` tests and a measured need - use
  `crossbeam`/`tokio` primitives.

## 11. Global state

Only when a runtime or FFI demands it (architecture.md). `OnceLock`/`LazyLock` for one-time
initialization; every reader handles "not initialized yet" (`get()` → `None` → log + error);
initialization and shutdown described in one `state.rs`. `static mut` is banned - use
atomics, `OnceLock` or a `Mutex`.

## 12. Send, Sync, 'static

- `tokio::spawn` needs `Send + 'static`: move owned data in (clone an `Arc` right before), do
  not fight lifetimes with `unsafe`.
- A `!Send` future (holding an `Rc`, a `RefCell` borrow or a `std` guard across an await) is a
  design signal: drop the value before the await. `spawn_local`/`LocalSet` only when the work
  is intentionally single-threaded.
- `Rc`/`RefCell` never in code that crosses threads; `Arc` + a short lock or a channel.

## 13. Runtimes

- One runtime per process, created by the binary (`#[tokio::main]` or an explicit builder in
  the composition root). Libraries do not create runtimes; they take what they need or stay
  runtime-agnostic.
- Desktop frameworks (Tauri) own a runtime - use theirs (`tauri::async_runtime`), do not start
  a second one.
- Runtime flavor and worker count are decisions in the composition root, not in libraries.

## 14. Testing concurrent code

- `#[tokio::test(start_paused = true)]` + `tokio::time::advance` instead of real sleeps.
- Deterministic tests: control the order through channels, not timing.
- Test the outcomes of section 8: callback never called, dropped, called twice (must be
  harmless), receiver gone.
- Custom synchronization → `loom` model tests; shared-memory and FFI races → ThreadSanitizer
  (systems.md).
- A flaky test is a bug report about the code or the test - fix the cause, never retry it.
