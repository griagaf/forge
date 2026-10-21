---
name: vue
description: Vue 3 + TypeScript standard for writing, changing and reviewing frontend code - research first, a strict layer ladder with imports only downward, state at the right level, explicit ownership of subscriptions and timers, minimal reactivity, typed boundaries, Pinia, Vitest, the Tauri IPC boundary and frontend security. Routes the task to the modules it needs.
paths:
  - "**/*.vue"
---

# Vue 3 + TypeScript

Goal: frontend code that **reads right the first time**, does not leak subscriptions and
timers, does not recompute needlessly, and keeps layer and window boundaries.

**Project rules win.** CLAUDE.md, the docs in `.claude/forge.json`, `tsconfig`, ESLint and
Prettier configs and the code around you override this pack where they differ. Formatting
belongs to Prettier and is not discussed here.

The language-agnostic base (proportion, reuse, duplicates, naming, comment budget, handoff)
is the forge `craft` methodology.

## Route the task

| Module | Read when |
|---|---|
| [style.md](style.md) | always: layers, state, lifecycle, reactivity, types, SFC, tests |
| [tauri.md](tauri.md) | the code imports `@tauri-apps/*`, uses generated bindings, windows, events or capabilities |
| [security.md](security.md) | user or remote content in templates, URLs, HTML, storage, tokens, `postMessage`, new dependencies; always in review |
| [antipatterns.md](antipatterns.md) | before handoff: scan the diff |
| [checklist.md](checklist.md) | reviewing |

## Order of work

```
- [ ] 1. Research: the target module, its index.ts, consumers, a neighbor composable/store solving a similar task, shared types
- [ ] 2. Reuse: existing primitive found (listener helper, channel, store, util) or "none fits" with the reason
- [ ] 3. Layer and owner: which layer the code lives in; who owns the state; who owns and disposes each subscription
- [ ] 4. Failure paths first: no data yet, closed window, IPC/HTTP failure or timeout, late response after unmount
- [ ] 5. Code: minimal reactivity, typed boundaries, project logger, i18n
- [ ] 6. Scan: antipatterns.md over the diff
- [ ] 7. Checks: type-check, unit tests, lint and format on touched paths; the project's all-checks before commit
```

Steps 1-2 are never skipped: a second mechanism "for local convenience" next to an existing
one is how frontends rot.

## The rules that matter most

- **Imports go only down the layer ladder** (style.md). An upward edge is a defect, not a
  compromise. Framework/core code never imports application code.
- **State on the lowest sufficient level**: local → composable → store → backend. One truth
  per state; no second copy "for convenience".
- **Every subscription, listener, timer and watcher has an owner and a disposal point**
  (scope disposal, an explicit `stop()`/`unlisten()`).
- **Minimal reactivity**: `computed` is pure; `watch` watches the minimal source;
  `shallowRef` for large replaced-as-a-whole data.
- **Typed boundaries**: no `any`, no `@ts-ignore`; external data (HTTP, IPC, storage,
  messages) is validated or typed by a generated contract; generated files are never edited.
- **Late answers are harmless**: async results check that the component/window/request is
  still current.
- **Errors**: the project logger with a `[Module]` prefix, never `console.*` in production
  code; explicit `catch` with a reason, never an empty one; no secrets in logs.
- **User-visible text only through i18n**.
- **Do not touch foreign code outside the task**: found a violation elsewhere → note it, move
  on. Inside files you change anyway, tidy what you touched.

## Handoff

Say what ran (type-check, tests, lint, format) and the result, what did not and why, which
runtime path (a window, a platform, a real backend) stays unverified, what was removed.
