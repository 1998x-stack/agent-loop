# Frontend Code Review — Agent Loop Console

**Reviewed files:** `frontend/src/` (13 files)
**Review date:** 2026-07-08
**Plan reference:** `docs/superpowers/plans/2026-07-08-agent-loop-console.md`

---

## 1. TypeScript Correctness

### 1.1 `any` usage — FOUND

**`App.tsx:34`** — Cast to `any` when accessing SSE event data:
```typescript
setState((prev: DashboardState | null) => prev ? { ...prev, status: (event.data as any).status, running: (event.data as any).status === 'init' } : prev);
```
**Severity: Medium.** The `SSEEvent.data` is typed as `Record<string, unknown>`. Two `as any` casts bypass type safety. The correct approach is to define a proper type guard or narrow via `'status' in event.data`, or define a discriminated union on `SSEEvent` so `data` is typed per event type.

### 1.2 `noUnusedLocals` / `noUnusedParameters` compliance

- **TopBar.tsx** — Both `☰` icons are identical (`sidebarOpen ? '☰' : '☰'`). The sidebarOpen state is read but never used to vary the icon. This is a logic bug, not a TS error (TS compiles fine since the difference is runtime, not type).
- **ChatView.tsx:3** — `useState` is imported but `setMessages` is never used (messages array is never modified after initial empty state). With `noUnusedLocals: true` this would fail if `setMessages` is unused — but since `useState` destructures it, TS allows it. However `messages` itself is read (`messages.length`, `messages.map`), so only `setMessages` is truly dead.
- **ChatView.tsx:14** — `handleKeyDown` fires `setInput('')` but this has no visible effect since there's no send logic to trigger on Enter. The input clear is a no-op side effect.

### 1.3 Missing type on `input` event

No issues found — `onChange={e => ...}` is properly inferred by React typings.

### 1.4 `undefined` vs `null` inconsistency

**DashboardView.tsx** uses `state?.status || 'loading'` which would falsely show `'loading'` if status is `'execute'` — wait, no, that's correct. But line `state?.status || 'chatting'` is the one in the toolbar badge. The issue is that when `state` is `null`, it shows `'loading'` but the `canExecute` check (`state && ...`) correctly short-circuits. So this is acceptable but fragile.

---

## 2. Component Completeness (vs Plan)

### 2.1 Missing `panels/` directory

**Plan (Task 13-14):** Separate files:
- `components/panels/OverviewPanel.tsx`
- `components/panels/FeaturesPanel.tsx`
- `components/panels/TimelinePanel.tsx`
- `components/panels/ArtifactsPanel.tsx`
- `components/panels/FilesPanel.tsx`
- `components/panels/SettingsPanel.tsx`

**Actual:** All panels are inlined as sub-components inside `DashboardView.tsx`.

**Severity: Low (style).** The inlining works, but it makes `DashboardView.tsx` 280+ lines with 8 components in one file. The plan's file-per-panel approach is better for maintainability.

### 2.2 Missing `DashboardTopBar.tsx`

**Plan (Task 13):** `components/DashboardTopBar.tsx`

**Actual:** The toolbar is inlined inside `DashboardView.tsx` (lines 248-270). The `TopBar.tsx` component exists but serves the app-level top bar, not the dashboard-specific toolbar.

**Severity: Low.** The inlined code is fine, but the plan clearly intended separation.

### 2.3 ChatView — Plan vs Actual Divergence

| Feature | Plan Spec | Actual |
|---|---|---|
| Props | `{ isNew: boolean }` | `{ taskId: string; taskName: string; onRun: () => void }` |
| Task creation flow | User enters name → creates task → shows messages | Task is pre-created, passed from parent |
| Asset upload | Full file upload via `fileInputRef` + `api.uploadAsset` | Not implemented |
| Message sending | Supports user messages with timestamps | Input exists but `Send` is disabled; only `onKeyDown` with no-op |
| Loading state | `loading` tracked | No loading state |
| Error handling | Catches run errors and shows in message list | Errors logged to console only |

**Severity: High.** The ChatView is essentially a skeleton. The plan called for a functional chat area with file upload, message history, and task creation flow. Current implementation has:
- A disabled Send button (`disabled` hardcoded)
- Messages array initialized empty and never populated
- No task creation UI (task is pre-created by parent)
- No file upload
- Run button wired to `onRun` prop but no loading/error UX

### 2.4 Missing "new task" route and flow

**Plan (Task 11 App.tsx):** Had routes like `/task/new` that redirected to ChatView with `isNew=true`. The actual `App.tsx` has no such route — `/task/:taskId` goes directly to `TaskRouter`, which renders `ChatView` only if `task.status === 'chatting'`. The "new task" flow goes through `CreateTaskModal` and immediately navigates to the chat view, but this works differently from the plan.

**Severity: Low-Medium.** The actual implementation achieves the goal, just via a different mechanism. The modal approach is arguably cleaner.

### 2.5 Plan's SSE-driven UI updates vs Actual

The plan's `DashboardView` had polling fallback (`setInterval(fetchState, 5000)`). The actual `DashboardView` has **no polling and no SSE-driven state refresh** for features/timeline/artifacts. The only SSE handling in the app-level `App.tsx` calls `refreshTasks()` on status changes (which refreshes the sidebar task list). The `TaskRouter` component handles SSE only for `status` events, updating `state.status` and `state.running`.

The actual `DashboardView` receives `state` as a prop and data is fetched by `TaskRouter` on mount. There's no mechanism to refresh dashboard panels when features update or progress changes.

**Severity: Medium.** Users won't see feature pass/fail changes or progress log updates without a manual refresh. The plan specifically called for "incremental, never full re-render" and polling as a safety net.

---

## 3. State Handling

### 3.1 Loading States

| Component | Loading | Empty | Error |
|---|---|---|---|
| App (task list) | ❌ No loading indicator; `<HistorySidebar>` renders blank list | ✅ "No tasks yet" | ❌ `.catch(() => {})` swallows errors silently |
| TaskRouter | ❌ Returns `null` on loading — blank screen | ✅ Route back to `/` on error | ❌ `.catch(() => navigate('/'))` — no error UI |
| DashboardView | ✅ Shows `state?.status \|\| 'loading'` in badge | ✅ Graceful fallbacks per panel | ❌ API errors in `onLoop`/`onAutoLoop`/`onCancel` logged to console only |
| ChatView | ❌ No loading indicator on run | ✅ Shows chatting-phase message | ❌ `console.error` only |
| CreateTaskModal | ❌ No loading spinner on create | ✅ Works | ❌ `console.error` only |

**Severity: Medium.** Multiple components show blank/empty screens instead of loading spinners. Error states are universally swallowed with console-only logging — no user-facing error toasts or inline messages.

### 3.2 `activeTaskId` hardcoded to `null`

**App.tsx:136:**
```typescript
activeTaskId={null}
```
The active task ID is never tracked. The sidebar item for the currently viewed task never gets the `.active` class. While this doesn't break functionality, it's a user experience gap.

**Severity: Low.** The sidebar works for navigation, but users lose visual context of which task is currently open.

### 3.3 ChatView — stale/never-updated messages

**ChatView.tsx:10** — `messages` state is initialized but never updated:
```typescript
const [messages] = useState<{ role: string; content: string }[]>([]);
```
No `setMessages` destructured. Messages are permanently empty. The Send button is hardcoded `disabled`. The entire chat interface is decorative.

**Severity: High.** The ChatView's messaging area is non-functional despite having a full chat UI shell.

---

## 4. React Best Practices

### 4.1 Hook dependencies — Correct

- **useSSE.ts:** `useEffect` dependency array `[]` is correct — EventSource connection is created once.
- **App.tsx:** `useCallback` on `refreshTasks` with empty deps, `useEffect` depending on `refreshTasks`, `useCallback` on `handleSSEEvent` depending on `refreshTasks` — this chain is correct.
- **TaskRouter:** `useEffect([taskId])` and `useCallback([taskId])` for SSE handler — both correct.

### 4.2 Stale closure risk in `useSSE`

**useSSE.ts:12-13** — Pattern is correct: the latest `onEvent` handler is stored in a ref:
```typescript
const onEventRef = useRef<EventHandler>(onEvent);
onEventRef.current = onEvent;
```
The `useEffect` has `[]` deps (never recreates EventSource), but `onEventRef.current` is updated every render. The `onmessage` callback reads `onEventRef.current`, so it always gets the latest handler. ✅ Correct.

### 4.3 Missing `useCallback` for handlers that are deps

**App.tsx:122** — `handleCreateTask` is passed to `CreateTaskModal` but is not wrapped in `useCallback`. Since `CreateTaskModal` is a simple component, this is fine. But if it were memoized, the reference would change every render.

### 4.4 State update with function form — Correct in pattern, but odd cast

**App.tsx:34** — The `setState` uses functional updater pattern (`prev => ...`), which is correct. But the inline type annotation `(prev: DashboardState | null)` is unnecessary and slightly misleading since TypeScript already infers the type from `useState<DashboardState | null>`.

---

## 5. API Client

### 5.1 Endpoint coverage

| Endpoint | client.ts | Used in components |
|---|---|---|
| `POST /api/tasks` | ✅ `createTask` | ✅ App.tsx `handleCreateTask` |
| `GET /api/tasks` | ✅ `listTasks` | ✅ App.tsx `refreshTasks` |
| `GET /api/tasks/{id}` | ✅ `getTask` | ✅ TaskRouter |
| `DELETE /api/tasks/{id}` | ✅ `deleteTask` | ❌ Not called anywhere in components |
| `POST /api/tasks/{id}/run` | ✅ `run` | ✅ TaskRouter `handleRun` |
| `POST /api/tasks/{id}/loop` | ✅ `loop` | ✅ DashboardView `onLoop` |
| `POST /api/tasks/{id}/auto-loop` | ✅ `autoLoop` | ✅ DashboardView `onAutoLoop` |
| `POST /api/tasks/{id}/cancel` | ✅ `cancel` | ✅ DashboardView `onCancel` |
| `GET /api/tasks/{id}/state` | ✅ `getState` | ✅ TaskRouter |
| `GET /api/tasks/{id}/features` | ✅ `getFeatures` | ❌ Not called |
| `GET /api/tasks/{id}/timeline` | ✅ `getTimeline` | ❌ Not called |
| `GET /api/tasks/{id}/artifacts` | ✅ `getArtifacts` | ❌ Not called |
| `GET /api/tasks/{id}/files` | ✅ `getFiles` | ❌ Not called |
| `GET /api/tasks/{id}/config` | ✅ `getConfig` | ❌ Not called |
| `POST /api/tasks/{id}/assets` | ✅ `uploadAsset` | ❌ Not called |
| `GET /api/tasks/{id}/prompts/{name}` | ✅ `getPrompt` | ❌ Not called |
| `PUT /api/tasks/{id}/prompts/{name}` | ✅ `updatePrompt` | ❌ Not called |

**Severity: High.** 11 out of 17 API methods are defined but never called in components. The dashboard panels (`features`, `timeline`, `artifacts`, `files`, `settings`) all receive their data via the parent `state` prop, but the parent only calls `getState` (and `getTask`). The panel-specific endpoints are never used.

### 5.2 Error handling

The `request` function properly throws on non-OK responses. However, all callers use `.catch(console.error)` or `.catch(() => {})` — no user-facing error notifications.

### 5.3 Timeout handling

**Not implemented.** The `fetch` API has no timeout configuration. If a request hangs (e.g., slow server), the UI will wait indefinitely. Adding an `AbortController` with a timeout would fix this.

**Severity: Low-Medium.** For a localhost-only console this is acceptable, but a timeout (e.g., 30s) would be a low-effort safety net.

---

## 6. SSE Integration

### 6.1 Reconnection handling

**useSSE.ts** — The current implementation:
```typescript
es.onerror = () => {
  setConnectionState('closed');
  // EventSource auto-reconnects; no action needed
};
```

**Assessment:** The `EventSource` API does auto-reconnect on connection loss. The plan notes this. However:
1. `connectionState` is set to `'closed'` immediately on error, but the `EventSource` may still be attempting reconnection. There's no way to distinguish "connection lost, retrying" from "permanently closed" without tracking retry behavior.
2. The StatusBar shows `Disconnected` even while EventSource is retrying. The user has no way to know reconnection is in progress.
3. On reconnection success (`onopen` fires again), the state correctly transitions to `'open'`. ✅

**Severity: Low.** Functional, but the UX feedback during reconnection could be better.

### 6.2 Event filtering

**useSSE.ts** — No filtering at the hook level. All SSE events from any task are passed to the handler. Filtering is done by each handler:
- App.tsx: `refreshTasks()` on any `status` or `feature_update` event (for any task) — this is correct for sidebar refresh.
- TaskRouter: Checks `event.task_id !== taskId` — correct for task-scoped events.

**No event type filtering at the hook level.** The hook passes all events (including `ping`) to `onEventRef.current`. The handlers catch JSON parse errors for ping events. This works but is slightly wasteful.

### 6.3 SSE events consumed vs available

Backend emits these event types: `status`, `progress`, `feature_update`, `feature_list`, `log`, `error`, `ping`.

Frontend handles:
- `status` → `TaskRouter` updates state.status, `App.tsx` refreshes task list
- `feature_update` → `App.tsx` refreshes task list
- `progress` → ❌ Not handled
- `feature_list` → ❌ Not handled
- `log` → ❌ Not handled
- `error` → ❌ Not handled
- `ping` → ❌ Ignored (parse error, caught silently)

**Severity: Medium.** The DashboardView doesn't receive real-time updates for progress deltas, feature list changes, or error events. The plan's incremental progress display recommendation (`.claude-progress.txt` append-only) is not implemented.

### 6.4 SSE disconnect cleanup

**useSSE.ts:27** — The `useEffect` cleanup calls `es.close()` correctly. ✅ All good.

---

## 7. Additional Findings

### 7.1 ChatView uses `taskId` prop but doesn't reference it

**ChatView.tsx** — `taskId` is in the interface but not used anywhere in the component body. The `onRun()` prop wraps the API call, so `taskId` is only needed if the component calls APIs directly.

### 7.2 TopBar icon is always the same

**TopBar.tsx:14:**
```typescript
{sidebarOpen ? '☰' : '☰'}
```
Both branches return `'☰'`. The sidebarOpen state doesn't change the icon, making the conditional redundant. A common pattern would be `☰` for open and `✕` or `←` for closed.

### 7.3 DashboardView `panels` variable duplicates `PANELS` constant

**DashboardView.tsx:16-24** defines `panels` array with `id`, `label`, `icon`. The plan suggests this should be a constant outside the component. It is, but the variable name `panels` (lowercase) is misleading — conventionally, constants use uppercase.

### 7.4 CSS class name inconsistency

The plan references `.dashboard-sidebar` and `.dashboard-content` selectors. The actual code uses `.dashboard-side-nav` and `.dashboard-panel-content`. The CSS file matches the actual code (`.dashboard-side-nav`). ✅ CSS is consistent with actual components.

### 7.5 `App.tsx` — `import React` not needed in React 17+/18 with JSX transform

**App.tsx:1** — `import React from 'react'` is imported but not used as a value (the JSX transform handles this). With `"jsx": "react-jsx"` in tsconfig, this import is unnecessary. It's present in `main.tsx`, `TopBar.tsx`, `HistorySidebar.tsx`, `StatusBar.tsx`, `EmptyState.tsx`, `ChatView.tsx`, `CreateTaskModal.tsx`, `DashboardView.tsx`.

**Severity: Very Low.** No functional impact, just import overhead.

### 7.6 CreateTaskModal input validation bug

**CreateTaskModal.tsx:16:**
```typescript
if (trimmed && /^[a-zA-Z0-9_\-.]$/.test(trimmed)) {
```
This regex uses `$` (end-of-string anchor) without `+` (quantifier). It only matches **single-character** names. A name like `my-app` would fail validation.

The correct regex should be `/^[a-zA-Z0-9_\-.\]+$/`.

**Severity: High.** Users cannot create tasks with names longer than 1 character. This is a blocking bug.

---

## Summary

| Category | Count | Key Issues |
|---|---|---|
| **TypeScript correctness** | 1 | `as any` casts in SSE handler |
| **Component completeness** | 5 | Missing panels files, ChatView non-functional, unused API endpoints, no SSE-driven UI updates, validation bug |
| **State handling** | 3 | No loading/error UIs, `activeTaskId` hardcoded null, chat messages never rendered |
| **React best practices** | 0 | Correct patterns used |
| **API client** | 3 | 11/17 endpoints unused in components, missing timeouts, silent error swallowing |
| **SSE integration** | 4 | Progress/deltas/errors not handled, reconnection UX muddy, redundant event type routing |
| **Other** | 2 | TopBar redundant ternary, CreateTaskModal regex bug |

### Critical (must-fix):
1. **CreateTaskModal.tsx:16** — Regex `/^[a-zA-Z0-9_\-.]$/` only matches 1-char names; needs `+` quantifier
2. **ChatView.tsx** — Messages system is entirely non-functional (no `setMessages`, disabled Send button)
3. **App.tsx:34** — `as any` casts bypass type safety for SSE events

### High Priority:
4. DashboardView has no mechanism to receive real-time updates for feature pass/fail, progress deltas, or new artifacts from SSE
5. All `.catch(console.error)` patterns — users never see error feedback
6. No loading spinners on task creation, run, loop operations
7. 11 API methods defined but never called — features/timeline/artifacts/files/config panels don't use their dedicated endpoints

### Low Priority:
8. Panel components inlined in DashboardView.tsx (280+ lines) instead of separate files per plan
9. `activeTaskId` never tracked, sidebar active state always null
10. TopBar's hamburger icon always `'☰'` regardless of sidebar state
