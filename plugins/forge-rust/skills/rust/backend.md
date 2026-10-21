# Backend: services, handlers, storage, external APIs

Read for HTTP/gRPC services, Tauri or other IPC commands, CLIs with side effects, databases,
queues, configuration, outbound HTTP and LLM clients. Layering is in
[architecture.md](architecture.md); concurrency in [async.md](async.md); attack classes in
[security.md](security.md).

## Contents

1. Thin entry points
2. Input at the trust boundary
3. Errors to responses
4. Authentication and authorization
5. Limits, timeouts, retries, idempotency
6. Databases
7. Configuration and secrets
8. Lifecycle and shutdown
9. Observability
10. Outbound HTTP
11. LLM and other model APIs
12. IPC commands (Tauri and similar)
13. Serialization contracts
14. Testing services

## 1. Thin entry points

A handler, command or CLI subcommand converts transport values to domain values, calls one
application function, converts the result and the error. Nothing else.

```rust
async fn create_plan(
    State(app): State<AppState>,
    user: AuthenticatedUser,
    Json(body): Json<CreatePlanRequest>,
) -> Result<Json<PlanResponse>, ApiError> {
    let request = plan::NewPlan::try_from(body)?;          // validation into domain types
    let plan = app.plans.create(&user, request).await?;   // the use case
    Ok(Json(PlanResponse::from(&plan)))                    // explicit conversion out
}
```

A handler with a transaction, three queries and a branch on business rules is a use case
that lost its way.

## 2. Input at the trust boundary

- Everything from the network, IPC, files and environment is untrusted until converted into a
  validated domain type. Do not pass `serde_json::Value` or raw request structs into the
  domain.
- `#[serde(deny_unknown_fields)]` on request DTOs where strictness matters (it does not work
  together with `#[serde(flatten)]`).
- **Size limits before parsing**: body limit (`axum::extract::DefaultBodyLimit`,
  `tower_http::limit::RequestBodyLimitLayer`), max collection lengths, max string lengths,
  max nesting depth for recursive formats; multipart/file uploads streamed with a cap.
- Validate semantics in `TryFrom` constructors: ranges, formats, cross-field rules. Return
  a typed validation error naming the field, never a panic.
- Path and query parameters are input too: ids parsed into newtypes; pagination limits
  capped.

## 3. Errors to responses

One boundary error type implements `IntoResponse` (or the framework's equivalent):

```rust
pub enum ApiError { NotFound, Forbidden, Invalid(ValidationError), Conflict, Unavailable, Internal }

impl From<plan::Error> for ApiError { /* explicit mapping, internal causes logged here */ }
```

- Status codes follow meaning: 400/422 invalid input, 401 unauthenticated, 403 forbidden (or
  404 to avoid leaking existence), 404, 409 conflict, 413 too large, 429 rate limited, 503
  dependency down, 500 for bugs only.
- The body carries a stable machine-readable code and a safe message (problem+json if the
  project uses it). **Never** internal messages, SQL, stack traces, paths or upstream errors.
- `Internal` is logged once with the cause and a request id; the response carries only the id.

## 4. Authentication and authorization

- Authentication produces a typed principal (an extractor/middleware yielding
  `AuthenticatedUser`); handlers that need it take it as a parameter - forgetting it fails to
  compile.
- **Authorization is checked on the object**, in the application layer: "may this user
  read/modify *this* plan?" - not only "is the user logged in" (IDOR, CWE-639).
- Deny by default: a missing role, policy or config means no access.
- Tokens: verify signature, expiry, audience and issuer; compare secrets in constant time;
  sessions rotate on privilege change; logout invalidates server-side state.
- Passwords: `argon2` (Argon2id) with per-user salt; never reversible encryption or fast
  hashes.

## 5. Limits, timeouts, retries, idempotency

- Every operation that waits has a timeout: inbound requests (`tower::timeout`), outbound
  calls (connect + total), DB queries (statement timeout / pool acquire timeout), locks
  (async.md).
- Concurrency and rate limits at the edge (`tower::limit`, a governor layer) for expensive
  endpoints.
- Retries only for idempotent operations and transient errors (timeouts, 502/503/429 with
  `Retry-After`), with exponential backoff, jitter and a cap on attempts and total time.
  Never retry validation errors, 4xx, or non-idempotent writes without an idempotency key.
- Idempotency keys for create/payment-like endpoints: the same key returns the first result.
- Queues and channels between components are **bounded**; a full queue applies backpressure
  or sheds load explicitly.

## 6. Databases

- Parameters are always bound (`sqlx::query!`/`query_as!` with compile-time checking, or `?`
  placeholders) - never `format!` into SQL. Dynamic `ORDER BY`/column names come from an
  allow-list enum.
- Transactions are short, explicit (`let mut tx = pool.begin().await?; ... tx.commit().await?`;
  drop = rollback) and contain no network calls or user waits.
- Migrations: versioned files (`sqlx migrate`, `refinery`), forward-only in production,
  applied at startup or by a deploy step - one way, documented. Migrations and the code that
  needs them ship together; destructive migrations need a data plan and the user's decision.
- Avoid N+1: fetch related rows in one query or a batched `IN`/`ANY`. Paginate with keyset
  (`WHERE id > $last ORDER BY id LIMIT $n`) for large tables.
- One pool per database, sized deliberately; acquire timeout set.
- SQLite: WAL mode, `busy_timeout`, one writer at a time; `rusqlite` is synchronous - call it
  through `spawn_blocking` or a dedicated thread, never on the async runtime's workers.
- Repository/storage adapters translate rows to domain types and DB errors to domain errors
  (unique violation → `Conflict`), so the domain never sees `sqlx::Error`.

## 7. Configuration and secrets

- One typed config struct, loaded once at startup (env and/or file), validated, **fail fast**
  with a clear message on missing or invalid values. No `env::var` calls scattered through
  the code.
- Secrets come from the environment or a secret store, live in `secrecy::SecretString` (no
  `Debug` leak), are never logged, never written to config files in the repo, never put in
  URLs.
- Defaults are safe defaults: TLS on, debug off, permissive CORS off, auth on.

## 8. Lifecycle and shutdown

- Graceful shutdown: on signal, stop accepting, let in-flight work finish within a deadline,
  then cancel the rest (`tokio_util::sync::CancellationToken`, `TaskTracker`), flush logs,
  close pools.
- Background tasks are owned (tracked and awaited on shutdown), never fire-and-forget
  `tokio::spawn` whose failure nobody sees.
- Health (alive) and readiness (dependencies reachable) endpoints for services that are
  orchestrated.

## 9. Observability

- A span per request/command (`tower_http::trace::TraceLayer`, `#[tracing::instrument]`)
  with a request id propagated to outbound calls and logs.
- Structured fields (`user_id`, `plan_id`, `status`, `elapsed_ms`), not interpolated strings.
- `skip` large and secret arguments in `#[instrument(skip(body, token))]`.
- Errors logged once, where handled. Metrics only if the project has them.

## 10. Outbound HTTP

- One `reqwest::Client` per process (or per upstream), reused - it pools connections.
- Timeouts set (`connect_timeout`, `timeout`), redirects limited, `rustls` TLS, certificate
  validation never disabled outside tests.
- `error_for_status()` or an explicit status match; never assume 200.
- Response size capped before buffering (`content_length` check + streamed read with a limit).
- URLs from users are SSRF risks: allow-list schemes and hosts, resolve and reject private,
  loopback and link-local addresses, re-check after redirects.

## 11. LLM and other model APIs

- Treat model output as **untrusted input**: parse structured output into typed structs with
  `serde` and validate it like a request body; reject or repair explicitly, never `unwrap`.
- Never execute, eval or pass model output to a shell, SQL, file paths or HTML without the
  same validation as user input. Prompt injection: content the model read (web pages, files,
  screen text) can steer it - keep tool permissions minimal and confirm side effects with the
  user where the product requires it.
- Timeouts, retries with backoff on 429/5xx, streaming with cancellation, token/size limits on
  both prompt and response, cost-relevant limits configurable.
- API keys as secrets (section 7); prompts and responses logged only when the product allows,
  with personal data redacted.
- Put the provider behind a port (architecture.md) so the domain is tested with a fake, and
  provider types never reach the domain.

## 12. IPC commands (Tauri and similar)

- `#[tauri::command]` (or any IPC handler) is a thin entry point: adapt arguments, call the
  application, return a typed, serializable error - never `String` errors built with
  `to_string()`.
- Arguments are **untrusted**: a compromised or buggy webview can send anything. Validate as
  in section 2; paths from the UI are checked against an allowed root.
- Grant the narrowest capability/permission per window; do not expose generic "run command",
  "read any file" or "eval" commands.
- Long or blocking work leaves the main thread (`async` command, `spawn_blocking`); results
  that arrive after the window closed must be harmless.
- **Event order is part of the contract**: emit "changed" only after the data the frontend
  will fetch in response is ready; comment such places in one line.
- Generated bindings (`tauri-specta`) are the single contract with the frontend: regenerate,
  never hand-edit.
- App state via `State<'_, T>` / `manage`, not globals; `AppHandle` passed explicitly.

## 13. Serialization contracts

- A format that leaves the process (API, file, IPC, DB JSON) is a contract: renames and type
  changes are breaking; add fields as optional; version when semantics change.
- Consistent casing via `#[serde(rename_all = "camelCase")]` where the consumer expects it.
- Enums: an explicit tag (`#[serde(tag = "type")]`) for anything a client switches on;
  unknown variants handled (`#[serde(other)]`) when clients may be older.
- Dates in RFC 3339 UTC; durations with explicit units; money never in floats.

## 14. Testing services

- Handlers through the real router: `tower::ServiceExt::oneshot` with a built `Router` and
  an app state wired to fakes or a test database.
- Databases with a real engine: `#[sqlx::test]` (ephemeral database per test) or SQLite
  in-memory - not mocks of the query layer.
- External HTTP with a local fake server (`wiremock`, `httpmock`), including timeouts, 429s
  and malformed bodies.
- Contract tests on the shared schema (OpenAPI, bindings) so both sides fail together.
- Every error mapping in section 3 has a test: domain error → status + code.
