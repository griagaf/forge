# Frontend anti-patterns

Scan the diff against this catalog before handoff. Most entries are real defects seen in
multi-window Vue + Tauri apps, not hypotheticals.

## A1. A second source of truth "for convenience"

```ts
// NO: the core already owns the list, the frontend keeps its own
const items = shallowRef<View[]>([])
export const addToShade = (view: View) => { items.value = [view, ...items.value] }
// YES: ask the owner; the frontend adds only presentation
const envelopes = await commands.shadeList()
```
Two lists always diverge; the divergence shows up somewhere else and costs more to find.

## A2. The event leaves before the data is ready

```rust
emit_shade_changed(&app);        // the frontend goes to read the pool...
emit_live_events(&app, events);  // ...which is updated only now
```
Symptom: "sometimes it does not appear". Emit order is part of the contract and is commented.

## A3. A request to a place that cannot answer

```ts
await busRequest(openChatChannel, request, TIMEOUT_MS) // NO: opening the chat steals focus, the overlay closes
await busEmit(openChatChannel, request)                // YES: no answer needed, do not ask for one
```
Otherwise every successful scenario logs a timeout.

## A4. A subscription without an owner

```ts
onMounted(async () => {
  await something()
  listen('event', handler)           // NO: the scope is gone after await, the listener outlives the component
})
useTauriEventListener(listen('event', handler))   // YES: synchronously in setup, disposal tied to the scope
```
Outside a scope: a helper with manual cleanup and an explicit `stop()`.

## A5. `watch` on too wide a source

```ts
watch(notifications, () => void emit(VIEWS_CHANGED))     // NO: fires on every avatar load
const ids = computed(() => [...viewsById.value.keys()].join('\n'))
watch(ids, () => void emit(VIEWS_CHANGED))               // YES: only what changes the result
```

## A6. An import up the ladder

```ts
import { useTauriEventListener } from '@/composables/useTauriEventListener' // in core/: NO
```
A framework that depends on the app can be neither reused nor tested alone. Move the part down.

## A7. A constant in the UI that a store needs

```ts
import { NOTE_BASE_SIZE } from '@/components/Canvas/Note/config'   // in stores/: NO
```
The import direction is the symptom; the location is the cause. Move the constant.

## A8. "If the core did not answer, decide ourselves"

```ts
const routing = await commands.takeRouting(view.id)
if (routing === undefined && mutedLocally.value) return   // NO: a second decision logic
if (routing !== 'popup') return                            // YES: no answer, no show - visible in the log
```

## A9. Wiring without a consumer

A channel, composable or type written "for the future" and connected to nothing is dead code
the reader takes for a working mechanism. Connect it or do not write it.

## A10. `console.*` instead of the project logger

```ts
console.log('shade pulled', items.length)                     // NO
debug(`[Notifications] shade pulled, count=${items.length}`)  // YES: lands in the log file, greppable prefix
```

## A11. A swallowed error

```ts
try { await busRequest(channel, payload) } catch {}           // NO
try { await busRequest(channel, payload) }
catch (err) { warn(`[Notifications] failed to close items: ${err}`) }   // YES
```
An empty `catch` only when the failure is provably harmless - with a comment why.

## A12. `enum` and `export *`

```ts
export enum WindowType { Main = 'main' }       // NO
export * from './types'                        // NO
export const WindowType = { Main: 'main' } as const                          // YES
export type WindowType = (typeof WindowType)[keyof typeof WindowType]
export type { ManagedWindow, WindowTypeConfig } from './types'               // YES: named contract
```

## A13. `any`, `@ts-ignore`, `eslint-disable`

Almost always a broken type at a boundary - fix it there. Legal `any` lives only in generated
files the linter ignores.

## A14. Editing a generated file by hand

Bindings, API clients and DB types are regenerated; a manual edit vanishes and lies about the
contract until then. Change the source, regenerate.

## A15. Importing another window's internals

```ts
import { useMessengerStore } from '@/windows/Messenger/stores/Messenger'   // from windows/Notifications: NO
```
Windows live in separate webviews - the import creates an illusion of shared state. Use the
channel.

## A16. A side effect in `computed`

```ts
const items = computed(() => { void commands.markSeen(ids); return list.value.filter(isVisible) }) // NO
```
`computed` may re-run often or not at all. Effects go into `watch` or handlers.

## A17. Nested clickable elements

```vue
<div @click="openGroup(group)"><button @click="closeGroup(group)" /></div>          <!-- NO: both fire -->
<div class="cursor-pointer" @click="openGroup(group)"><button @click.stop="closeGroup(group)" /></div>
```
No `<button>` inside `<button>`. The outer action must also be reachable by keyboard.

## A18. A string in the template instead of i18n

```vue
<span>Notifications</span>                       <!-- NO -->
<span>{{ t('notifications.title') }}</span>      <!-- YES -->
```

## A19. A module singleton without a reason

```ts
const cache = new Map<string, View>()   // NO: silently outlives everything
```
If needed, a comment says what it must outlive and why a reset would break behavior.

## A20. An answer arriving into a closed window or a stale request

```ts
const data = await commands.something()
state.value = data                      // NO: the window may be closed, a newer request may have started
```
Check a revision/request id or abort; make late answers harmless.

## A21. `v-html` with data, URLs without scheme checks

```vue
<div v-html="message.body" />              <!-- NO: XSS = command execution in a desktop app -->
<a :href="profile.website">                <!-- NO: javascript: URLs -->
```
Sanitize or render a safe subset; validate URL schemes (security.md).

## A22. A secret in the bundle

```ts
const key = import.meta.env.VITE_OPENAI_KEY   // NO: every VITE_ variable is public
```
Secrets live in the backend or the OS keychain.

## A23. Index as `v-for` key on a changing list

```vue
<Row v-for="(row, i) in rows" :key="i" />     <!-- NO: state jumps between rows -->
<Row v-for="row in rows" :key="row.id" />      <!-- YES -->
```

## A24. A timer guessing an animation's duration

```ts
setTimeout(resolve, 200)   // NO: breaks when CSS changes
```
Resolve on the transition's event (`@after-leave`).
