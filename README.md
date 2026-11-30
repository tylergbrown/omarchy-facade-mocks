# Facade Mocks for Omarchy

Unit-test Omarchy shell plugins **without a VM**. Facade Mocks loads your plugin's real QML in a
headless Qt engine, in place of the facades it sees in the Omarchy 4.0.4 shell:

- the bar API (`bar`, `moduleName`, `settings`), bar click routing, tooltips and popouts
- the scoped shell API (`bar.shell`: summon / hide / toggle / isPluginOpen / updateEntryInline)
- `qs.Commons` (Style, Color, Border, Util) and `qs.Ui` (WidgetButton, BarIconButton, BarIndicator, BarWidget)
- Quickshell: `Quickshell.env`, `Timer`, and `Quickshell.Io` (Process, StdioCollector, SplitParser, FileView, IpcHandler)

Tests run in about a second each. Commands are scripted (or run for real in a sandboxed HOME),
timers run on a **virtual clock**, and file writes cannot leave the sandbox.

The mocks are **validated against the real shell**. A probe plugin records the real facade shapes,
behaviour and event order inside Omarchy 4.0.4. The same probe then runs under the mocks, and
`fmock diff` compares the two recordings. Current result: **MATCH**: 24 facades and 2,131 members,
33 behaviour cases, 22 events, 0 failures (75 differences are documented with a reason in
`snapshots/known-deviations-4.0.4.json`). See `samples/diff-report.md`.

## Install

```bash
git clone https://github.com/tylergbrown/omarchy-facade-mocks
cd omarchy-facade-mocks
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt        # PySide6-Essentials >= 6.8 (tested with 6.12)
bin/fmock test tests                   # the self-tests: should say OK
```

The plugin examples (`bin/fmock test examples`) need the Waybar Bridge, Later and Lend Mode
checkouts next to this repo, or `FMOCK_PLUGINS=/folder/holding/them`. Without them they are skipped.

No display is needed: Facade Mocks uses Qt's `offscreen` platform. Works on any Linux; the
real-command mode (`real=True`) expects your plugin's own scripts to run on the test machine.

## Quick start

```python
# tests/test_my_widget.py
from facade_mocks.testing import WidgetTestCase

class MyWidgetTest(WidgetTestCase):
    plugin = "../my-widget"              # a plugin folder with manifest.json

    def test_shows_battery(self):
        h = self.widget({"interval": 5})               # your shell.json entry (without id)
        h.on_process("battery-status", stdout="41%\n")  # script the command
        h.load()
        self.assertEqual(h.text, "41%")
        h.advance(5000)                                  # virtual time: the poll Timer fires
        self.assertRan(h, "battery-status", times=2)
        self.assertTrue(h.click())                       # routed like the real bar
        h.assert_clean()                                 # no QML errors or warnings
```

```bash
bin/fmock test tests -v
```

## Commands

| Command | What it does |
|---|---|
| `fmock test [paths] [-k name] [-v]` | Discover and run widget tests (unittest). |
| `fmock load PLUGIN [--settings JSON] [--respond NAME=OUT] [--real NAME] [--advance MS] [--click left]` | Load one widget and print what it shows as JSON, with no test file needed. |
| `fmock lint PLUGIN` | Static checks for the 4.0.4 pitfalls these mocks found (see `samples/lint-example.txt`). |
| `fmock diff [--markdown FILE] [-v]` | Run the probe under the mocks and diff it against the real recording. |
| `fmock regen [SNAPSHOT]` | Regenerate the Style / Color / Border mocks from a real recording. |

The full function guide with use cases is in **[GUIDE.md](GUIDE.md)**.

## What these mocks taught us about Omarchy 4.0.4

These come from the real recording; the mocks reproduce them, so tests catch them:

1. `bar`, `moduleName` and `settings` are injected **after** `Component.onCompleted`
   (`bar` is null and `settings` is `{}` at that point). React in `onSettingsChanged` or a binding.
2. A widget gets only the properties it **declares** (`property var bar`, `property var settings`...).
3. Manifest `barWidget.defaults` are **not** merged into `settings`; enabling a plugin writes only `{"id"}`.
   Always keep a fallback for every key.
4. Unqualified `Color.foreground` is `undefined` (Qt's own `Color` wins). Use `import qs.Commons as Commons`
   and `Commons.Color.foreground`.
5. `Quickshell.env("UNSET")` returns `null`, not `""` or `undefined`.
6. Process order: `runningChanged(true)`, `started`, output, collector `streamFinished`, `exited(code, status)`,
   `runningChanged(false)`. Inside `onExited`, `running` is already false and restarting works.
7. The bar ignores clicks on targets that are invisible, have opacity 0, or are not interactive.
8. `bar.shell` is scoped to your own plugin id; calls for other ids return false.

More detail, with the Waybar Bridge double-run finding, is in `samples/findings.md`.

## Known limits (honest list)

- **Bar widgets only.** Panels, popout windows, `qs.Ui` Panel/Toggle/Slider and other window
  types are not mocked yet. Plugins load as long as they don't use them.
- `Date.now()` is the real clock (QML makes it read-only). Virtual time drives `Timer` and
  scripted processes; write date-based tests relative to `Date.now()`.
- The mock `Timer` shadows QtQuick's only when `import Quickshell` comes **after** `import QtQuick`
  (the usual order). `fmock lint` flags the other order.
- The real shell injects `bar` and `settings` twice; the mock does it once. Logic that relies on the
  count will differ.
- `FileView` writes into a missing parent folder, and the exit code after killing a process
  (`15, 1`), are close approximations that are not yet verified against the real shell.
- Style / Color / Border values are a static snapshot of the default theme (`fmock regen` updates them).
- `serviceFor()` / `firstPartyServiceFor()` return `null`: no shell services are mocked.

## Re-recording for a new Omarchy version

1. Copy `probe/` into the VM as `~/.config/omarchy/plugins/tb.facade-probe/`, enable it
   (`omarchy plugin enable tb.facade-probe`) and add it to the bar.
2. Wait about 6 seconds. The probe shows `probe ✓` and writes `~/.local/state/facade-probe/shapes.json`.
3. Copy that file to `snapshots/omarchy-<version>.json`, then run
   `fmock regen snapshots/omarchy-<version>.json` and `fmock diff --snapshot snapshots/omarchy-<version>.json`.
4. Fix the mocks or document each new difference in a deviations file, then remove the probe from the VM.

## Repository layout

```
bin/fmock              CLI
facade_mocks/          harness, host (virtual clock, processes, files, IPC), diff, lint, testing
facade_mocks/qml/      the mock QML modules (Quickshell, Quickshell.Io, qs.Commons, qs.Ui, FacadeMocks)
probe/                 the recording plugin (runs in the real shell and under the mocks)
snapshots/             real 4.0.4 recording + documented deviations
examples/              tests for Waybar Bridge, Later and Lend Mode
tests/                 self-tests for the harness, diff and lint
samples/               a diff report, a test run, lint and load output, and a real-bar screenshot
```

## License

MIT, © 2026 Tyler Brown. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md) (Omarchy is MIT
© David Heinemeier Hansson; Quickshell is LGPL; no Quickshell code is copied).
