# Vue + TypeScript style

Rules from SKILL.md with examples. Violations as a catalog: [antipatterns.md](antipatterns.md).
The Tauri boundary: [tauri.md](tauri.md).

## Contents

1. Layers and dependencies
2. Modules and barrels
3. State ownership
4. Lifecycle and subscription ownership
5. Reactivity
6. Async and races
7. Types
8. SFC
9. Errors, logs, i18n
10. Comments and names
11. Performance
12. Accessibility
13. Tests

## 1. Layers and dependencies

Find the project's ladder (docs, folder structure, lint rules). Without one, the default:

```
app, router, bootstrap        composition root: assembles the app
pages / views / windows       screens; a window in a multi-window app is a mini-app
features / components         UI: feature components, then shared components
composables                   reusable behavior without markup
stores                        application state (Pinia, setup style)
core / services / api         framework pieces, API clients, IPC wrappers
utils, i18n, platform         infrastructure without domain knowledge
types, generated              leaves: import nothing above them
```

**Imports go only down.** Check with a search:

```sh
# upward edges from lower layers - must be empty in new code
grep -rnE "from '@/(pages|views|windows|components|features|composables|stores)" src/core src/utils
```

Three defects that look the same - identify which before fixing:
1. **Framework inversion**: `core` imports an app composable. Move the needed part down into
   `core`.
2. **A constant in the wrong place**: a store imports `components/**/config`. Move the
   constant to a layer both can reach; do not turn the import around.
3. **A utility with state**: `utils/layout.ts` reads a store. Pass the state as an argument.

Inside a window or feature folder, the same ladder applies. Windows/features do not import each
other's internals: they talk through the documented channel (events, a bus, the backend).

## 2. Modules and barrels

- A module exposes its surface through `index.ts` with **named** re-exports:
  `export { useWindowChannel } from './useWindowChannel'`, `export type { ManagedWindow } from
  './types'`. `export *` leaks internals and erases the contract.
- Do not import around a barrel into a module's internals; if you need to, the barrel is
  incomplete or the boundary is wrong.
- One file, one role: types, constants, a protocol definition shared by two sides, one
  composable per file. Small files with a distinct role are fine; a file is large only when
  its ownership is indivisible.
- Every export has a consumer outside its own barrel; wiring "for the future" is dead code.

## 3. State ownership

Choose the lowest sufficient level:

| Where | When | With |
|---|---|---|
| local in a component | does not outlive the component | `ref`, `computed` |
| composable, per call | reusable behavior, each caller has its own state | a `use*` function |
| composable, module singleton | must outlive unmounting | module-level `ref` **+ a comment why** |
| Pinia store | application state many places need | `defineStore(id, () => { ... })` |
| backend (Rust core, server) | a truth or decision shared by windows/clients | command + event |

```ts
export const useContextsStore = defineStore('contexts', () => {
  const items = ref<Context[]>([])
  const active = computed(() => items.value.find(item => item.isActive))
  return { items, active }
})
```

- Setup-style stores; `storeToRefs` when destructuring state in components.
- **One truth per state**: if the backend owns a list or a decision, the frontend reads it from
  the owner and adds only presentation. A frontend copy "for convenience" diverges.
- A module singleton in a composable is a deliberate exception with a comment saying what it
  must outlive and what breaks if it resets.

## 4. Lifecycle and subscription ownership

The main leak source, worse in multi-window apps. **Everything that subscribes has an owner and
a disposal point.**

- Event listeners, IPC listeners, bus handlers, timers, intervals, observers
  (`ResizeObserver`, `IntersectionObserver`), DOM listeners, `watch` created outside setup.
- In `<script setup>` or a composable called **synchronously** from setup, tie disposal to the
  scope: `tryOnScopeDispose` / `onScopeDispose`, the project's listener helper, VueUse
  (`useEventListener`, `useTimeoutFn`, `useIntervalFn`, `useResizeObserver`).
- After an `await`, inside an event handler or in a store, there is **no current scope**:
  `onUnmounted`/`onScopeDispose` there silently does nothing or warns - keep the returned stop
  function and call it explicitly, or use an `effectScope()` you own.
- Async listener registration (`listen()` returns a Promise of the unlisten function): if the
  scope is disposed before the promise resolves, unlisten as soon as it does.
- A handler registry keyed by name (one handler per channel) silently overwrites on a second
  registration - check that one place serves the channel.
- Promises waiting for an animation or an event are resolved by that event (`@after-leave`),
  never by a `setTimeout` guessed to match a CSS duration.

## 5. Reactivity

- `computed` for derived values; pure - **no side effects**, no async, no mutation.
- A value read several times in a template is a `computed`, not a method call.
- `watch` the **minimal source**: if only the composition of a list matters, watch a derived
  signature (`computed(() => ids.join('\n'))`), not the list that also changes when an avatar
  loads.
- `shallowRef` for large data replaced as a whole (lists from the backend, maps); `markRaw` for
  objects that must never be reactive (class instances, SDK clients, handles, big immutable
  data).
- Do not create new objects/arrays in a `computed` that is compared by identity downstream - it
  "changes" every time.
- `watch(..., { immediate: true })` instead of duplicating the body in `onMounted`;
  `onWatcherCleanup` (3.5) or the `onCleanup` argument to cancel the previous run's work.
- Reactive props destructuring (3.5): destructured props stay reactive in the template, in
  `computed` and in `watch(() => prop)`; a closure created once captures the current value -
  read through `computed` or a getter there.

## 6. Async and races

- A response that arrives after the component unmounted, the window closed or a newer request
  started must be **harmless**: compare a request id/revision, abort with `AbortController`, or
  cancel in `onWatcherCleanup`. "It usually arrives in time" is not a guarantee.
- Every `await` of IPC or HTTP has a failure path: a typed error state, a log line, a user-
  visible message where the user can act.
- Data from a pool/store is read only after it is ready (`isReady`, `untilReady()`), not on the
  assumption that it is.
- No floating promises: `void promise` only when failure is handled inside; otherwise `await`
  or `.catch`.

## 7. Types

- `strict` TypeScript; `noUncheckedIndexedAccess` where the project has it.
- **No `any`** in hand-written code; `unknown` + narrowing for external data. `@ts-ignore` is
  banned; `@ts-expect-error` and `eslint-disable` only with a comment why it cannot be fixed.
- Prefer `type` aliases unless the project uses `interface` (follow the majority); `interface`
  where declaration merging or `extends` hierarchies are the point.
- **Const objects `as const` instead of `enum`** (works with `erasableSyntaxOnly`, no runtime
  surprises):

  ```ts
  export const WindowType = { Main: 'main', Preview: 'preview' } as const
  export type WindowType = (typeof WindowType)[keyof typeof WindowType]
  ```
- Discriminated unions for states (`{ status: 'loading' } | { status: 'ready'; data: T } |
  { status: 'error'; error: AppError }`) instead of several booleans.
- Branded types for ids that must not mix (`type UserId = string & { readonly __brand:
  'UserId' }`); do not brand data whose origin does not check the brand - declare the boundary
  honestly.
- `satisfies` to check literal configs without widening.
- Runtime validation (zod/valibot or the project's choice) for data the type system cannot
  vouch for: HTTP responses without a generated client, storage, `postMessage`, URL params.
- A function type declared next to the function when the signature is the contract:

  ```ts
  type UseWindowContent = (isReady: Ref<boolean>) => { showContent: Ref<boolean>; hide: () => Promise<void> }
  export const useWindowContent: UseWindowContent = isReady => { /* ... */ }
  ```
- Generated files (API clients, IPC bindings, DB types) are never edited by hand.

## 8. SFC

- `<script setup lang="ts">` always.
- Props: `defineProps<{ items: Item[]; maxHeight?: number }>()` with reactive destructuring and
  defaults in the destructure; if only the template needs props, do not bind them.
- Emits typed: `defineEmits<{ close: [items: Item[]] }>()`; `defineModel` for v-model.
- `useTemplateRef('name')` for template refs (3.5); `useId()` for accessible ids.
- Composables return an object with named fields, never a tuple.
- Handlers `handleSomething`; actions are verbs (`pullShade`, `dismissShade`).
- `v-for` keys are stable ids, never the index for lists that change.
- No `v-if` together with `v-for` on one element.
- Nested interactive elements: no `<button>` inside `<button>` (invalid HTML). A clickable card
  with an inner button: the inner button uses `@click.stop`, and the card's action is reachable
  by keyboard (a link/button element for the primary action, not a bare `div`).
- Classes: the project's CSS approach (Tailwind order by its Prettier plugin, scoped styles).

## 9. Errors, logs, i18n

- Logs through the project logger (`@tauri-apps/plugin-log` in Tauri apps, the app's logger
  otherwise) with a `[Module]` or `[Module:instanceId]` prefix. `console.*` stays out of
  production code (lint it).
- A failure the user cannot act on is logged and the app continues (fail-open) through an
  **explicit** `catch` with a reason; an empty `catch {}` only when failure is provably
  harmless, with a comment.
- Never log tokens, passwords, message bodies, personal data.
- Every user-visible string goes through i18n (`t('key')`), with plural rules; dates and numbers
  through `Intl` or the i18n formatter.

## 10. Comments and names

- Comments in the project's language, explaining **why** ("the overlay closes on blur, so no
  one is left to receive the answer"), never what.
- A magic number chosen from experience gets the experience next to it: what bug, which
  platform, what breaks if removed.
- JSDoc on exported functions with a non-obvious contract: when to call, what is forbidden,
  what is returned, which field goes where.
- Files: `camelCase.ts` for code, `PascalCase.vue` for components, `index.ts` barrels,
  `__tests__/name.spec.ts` (or the project's layout).

## 11. Performance

Measure first; then the usual causes: lists without stable keys, deep watchers on large data,
deep reactivity on big immutable structures (`shallowRef`/`markRaw`), long lists without
virtualization, heavy computation in templates, eager loading of rarely used routes/components
(`defineAsyncComponent`, lazy routes), event handlers without debounce on high-frequency events.

## 12. Accessibility

Semantic elements for actions (`button`, `a`), labels for inputs, focus management in dialogs
and overlays, keyboard reachability, visible focus, `aria-*` only to fill real gaps, color
contrast. A new interactive component is usable with a keyboard alone.

## 13. Tests

- Vitest; files next to the code in `__tests__/` (or the project's layout).
- Test what is easy to get wrong: call-order contracts, edge cases, idempotency, race
  handling (late responses), cleanup (listener removed on unmount).
- Components through rendered output and user events (`@vue/test-utils` or Testing Library),
  not internal state.
- Mock only boundaries: Tauri IPC with `mockIPC` from `@tauri-apps/api/mocks`, HTTP with `msw`,
  time with fake timers. Stores in tests: `createTestingPinia` or a fresh `createPinia()`.
- Test names state the rule, in the project's language: `'primary - marks shown first, then
  opens the chat, in this order'`. A test that guards a known regression references it.
- No snapshot of whole components as the only assertion.
