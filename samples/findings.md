# Findings from recording Omarchy 4.0.4

Recorded on 2026-11-30 with the probe plugin in Omarchy 4.0.4 (try-omarchy runtime 4.0.4-8,
Hyprland 0.56, Qt 6.12.0, Quickshell 0.3.2-1). All of them except the double injection are
reproduced by the mocks and covered by tests in `tests/`.

## Injection and settings

- `bar`, `moduleName` and `settings` are set through `Qt.callLater` **after** the widget completes:
  in `Component.onCompleted`, `bar` is `null` and `settings` is `{}`.
- A widget receives only the properties it declares. Without `property var bar`, there's no `bar`.
- The real shell sets `bar` and `settings` twice at start-up (the mock sets them once).
- `omarchy plugin enable` writes only `{"id": "..."}` to shell.json. Manifest `barWidget.defaults`
  are shown in the settings panel but are **not** merged into `settings`.
- `bar.shell.updateEntryInline(id, settings)` replaces the entry with `{id, ...settings}` and returns
  `true` only when something changed. It works only for your own id.

## Facades

- Unqualified `Color.foreground` is `undefined`: Qt 6.12's built-in `Color` namespace wins. Use
  `import qs.Commons as Commons` with `Commons.Color.foreground`.
- `Quickshell.env("NOT_SET")` returns `null`.
- `bar.shell` (summon, hide, toggle, isPluginOpen) is scoped to the plugin's own id.
- The bar delivers a click only to a target that is visible, has opacity ≠ 0, and is interactive and
  pressable, not concealed.

## Process and FileView event order

- Process: `runningChanged(true)`, `started`, output, collector `streamFinished`,
  `exited(code, 0)`, `runningChanged(false)`. Inside `onExited`, `running` is already `false` and
  `processId` is `null`; setting `running = true` there restarts the process.
- FileView: a missing file gives `loadFailed(2)`. A watcher sees `fileChanged` before the writer
  gets `saved`. The order between two different FileViews is not fixed.

## Found in our own plugins

- **Waybar Bridge** runs its command twice at start-up: once from the poll Timer's
  `triggeredOnStart`, then again 150 ms later, because `cmd` changes from `""` to the real command
  when settings arrive after completion (`onCmdChanged` → `refreshSoon`). It's harmless for most
  modules but doubles the cost of slow scripts. `examples/test_waybar_bridge.py` documents it; it is
  reported, not fixed here.
