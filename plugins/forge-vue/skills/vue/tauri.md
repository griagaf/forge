# Tauri boundary (frontend side and app security)

Read when the code imports `@tauri-apps/*`, uses generated bindings, events, windows, or
touches `tauri.conf.json` / `capabilities/`. The Rust side of commands is in the forge-rust
pack (`backend.md`, IPC commands).

## Contents

1. The contract: generated bindings
2. Commands and events
3. Listener ownership
4. Multi-window apps
5. Capabilities and permissions
6. CSP and content
7. Files, assets, shell
8. Testing

## 1. The contract: generated bindings

- When the project generates bindings (`tauri-specta`, `ts-rs`, a custom generator), the
  generated file is the **only** source of command and event types. Never edit it by hand;
  change Rust, regenerate with the project's command, commit both.
- Do not invent a parallel transport: no raw `invoke('string_name')` or string-named `emit`
  where a typed command or event exists.
- `invoke` rejects with the serialized Rust error: handle it as the typed error the bindings
  declare (a `Result`-shaped union with specta), not as `string`.

## 2. Commands and events

- A **command** is a request to the owner of the truth; an **event** is a notification
  "something changed - re-read". Do not mix: an event carrying a payload that a command can
  also return creates two versions of the truth.
- **Emit order is part of the contract**: if the frontend fetches data on an event, the
  backend emits after the data is ready. Such places carry a one-line comment on the Rust side.
- A decision owned by the core (routing, app mode, which window shows what) is not duplicated
  in the frontend: the frontend executes and renders. No "if the core did not answer, decide
  ourselves" fallback.
- A command result can arrive after the state changed: re-check relevance or let the backend
  decide at read time.

## 3. Listener ownership

`listen()`/`once()` return a Promise of an unlisten function. Wrap them in the project's helper
(or write one once) that ties unlisten to the Vue scope and handles disposal before the promise
resolves:

```ts
useTauriEventListener(events.shadeChanged.listen(() => void pullShade()))
```

- Call such helpers synchronously in setup; after an `await` or in a store there is no scope -
  use a helper with manual cleanup and call `stop()` yourself.
- Window-scoped events (`getCurrentWebviewWindow().listen`) vs app-wide events (`listen`): pick
  deliberately; app-wide handlers in every window run once per window.

## 4. Multi-window apps

- Each window is its own app: own entry (`main.ts`, `index.html`, `App.vue`), own Pinia
  instance, its own memory. Importing another window's store creates the illusion of shared
  state that does not exist.
- Windows communicate only through the documented channel: backend commands/events, or the
  project's typed bus (request/response with timeout vs fire-and-forget emit).
- **Request vs emit**: a request waits for an answer with a timeout. If the action moves focus
  (opening another window), an overlay that closes on blur will never answer - use emit.
  Otherwise every successful scenario logs a timeout and real errors drown in the noise.
- Overlays closing on blur must survive spurious focus oscillations on some platforms
  (debounce, documented with the platform bug next to the constant).
- Window types/labels are declared in one place; adding a window is one edit that the type
  system propagates.

## 5. Capabilities and permissions

Tauri v2 grants IPC access per window through capability files (`src-tauri/capabilities/*.json`).
- **Least privilege**: each window gets only the commands and plugin permissions it uses;
  no `core:default` + wildcard plugin permissions "to make it work".
- Plugin scopes are narrow (fs: specific directories via `$APPDATA/...`, not `**`; http: allowed
  URLs; shell: no generic `execute`/`spawn` of arbitrary programs; `opener` only for validated
  URLs).
- Remote content: a window that loads remote URLs gets **no** IPC capability unless explicitly
  required and scoped by `remote.urls`.
- New commands are added to the capability of the window that needs them, in the same change.

## 6. CSP and content

- A strict CSP in `tauri.conf.json` (`app.security.csp`): `default-src 'self'`, no
  `unsafe-eval`, no remote scripts; `connect-src` lists only the backends used (`ipc:`,
  `http://ipc.localhost` are added by Tauri).
- Do not disable CSP injection (`dangerousDisableAssetCspModification`) or enable
  `withGlobalTauri` without a reason; consider the isolation pattern (`app.security.pattern`)
  for apps rendering untrusted content.
- Never render remote or user HTML with IPC access (security.md: XSS in a Tauri app is
  code execution through commands).

## 7. Files, assets, shell

- File paths from the UI are untrusted on the Rust side; on the frontend, never build paths by
  string concatenation - use `@tauri-apps/api/path` (`join`, `appDataDir`).
- `convertFileSrc` serves files through the asset protocol: its scope in the config must be
  as narrow as the feature.
- Opening URLs or files with the system handler (`opener`/`shell.open`): validate the scheme
  (`https:` and known ones only), never `file:` or custom schemes from user input.

## 8. Testing

- `mockIPC` (`@tauri-apps/api/mocks`) for commands, `mockWindows` for window APIs; clear mocks
  after each test (`clearMocks`).
- Test the contract points: emit-order-dependent fetches, request vs emit choice, listener
  removal on unmount, late command results after unmount.
