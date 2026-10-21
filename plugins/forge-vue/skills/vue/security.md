# Frontend security

The forge `security` methodology applies (threat model, sources to sinks, insecure defaults,
verification). In the frontend the attacker controls everything the app renders from users,
remote services, URLs, storage and messages - and in a desktop app (Tauri, Electron) XSS is
not "just" XSS: script in the webview can call every command the window is allowed.

## Contents

1. Rendering untrusted content (XSS)
2. URLs and navigation
3. Secrets and tokens
4. Messages and cross-origin
5. Untrusted data handling
6. Dependencies and build
7. Desktop specifics

## 1. Rendering untrusted content (XSS)

- Template interpolation `{{ }}` and attribute bindings escape by default - keep it that way.
- `v-html`, `innerHTML`, `insertAdjacentHTML`, `document.write`: only with content sanitized by
  a maintained sanitizer (DOMPurify) with a strict config, and preferably never for user content
  at all (render markdown to a safe subset).
- Never compile templates from data (`compile()`, runtime template strings, `new Function`,
  `eval`, string `setTimeout`).
- Dynamic component names or `:is` from data: allow-list.
- Styles from data (`:style` with user strings) can exfiltrate via `url()` - allow-list values.

## 2. URLs and navigation

- `:href`, `:src`, `window.open`, router pushes with user-controlled URLs: allow-list schemes
  (`https:`, `mailto:`), reject `javascript:`, `data:`, `vbscript:`, `file:`; parse with
  `new URL()` and check `protocol`/`host`, never with `startsWith` on the raw string.
- Open redirects: a `redirect`/`next` query parameter only to internal routes (a path starting
  with a single `/`, checked after parsing).
- External links opened in the system browser, not navigated inside an app webview.

## 3. Secrets and tokens

- **Nothing secret in the frontend bundle**: `VITE_*` (and similar) variables are public.
  API keys for paid services, signing keys and service credentials live on a backend.
- Web apps: session tokens in `HttpOnly`, `Secure`, `SameSite` cookies, not `localStorage`
  (any XSS reads it). Desktop apps: credentials in the OS keychain through the Rust side, not in
  `localStorage` or plain files.
- Never log tokens, passwords, message bodies or personal data; scrub them from error reports.

## 4. Messages and cross-origin

- `window.addEventListener('message')`: check `event.origin` against an allow-list and validate
  `event.data`'s shape before use; `postMessage` with an explicit `targetOrigin`, never `'*'`
  for sensitive data.
- Iframes of untrusted content: `sandbox` attribute with minimal permissions.
- CORS is a server control; the frontend never relies on "the browser will block it".

## 5. Untrusted data handling

- Validate data from HTTP without a generated client, storage, URL params and messages at
  runtime before trusting its shape.
- Prototype pollution: deep-merging or assigning untrusted JSON into objects (`merge`,
  `Object.assign` with nested keys, `obj[key] = value` with `key` from data) - reject
  `__proto__`, `constructor`, `prototype`; use `Map` or `Object.create(null)` for dictionaries
  keyed by data.
- ReDoS: regular expressions with nested quantifiers run on user input (`(a+)+`) - simplify or
  bound the input length.
- Client-side checks (permissions, validation) are UX only; the backend enforces them.

## 6. Dependencies and build

- Lockfile committed; installs in CI with the frozen lockfile; the package manager's audit
  (`npm audit`, `pnpm audit`, `bun audit`) in the gates or periodically.
- New packages: maintained, adoption, install scripts (`postinstall`), typosquat-like names,
  size - research before adding, and tell the user.
- Source maps and debug builds do not ship secrets or internal endpoints you would not publish.

## 7. Desktop specifics

- XSS in a Tauri/Electron webview = code execution through every allowed command. Keep
  capabilities minimal, CSP strict, and no remote content in privileged windows (tauri.md).
- Arguments sent to commands are validated on the Rust side regardless of frontend checks.
- Deep links and custom URL schemes are untrusted input: parse and validate before routing.
