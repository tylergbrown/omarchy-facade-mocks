# Facade Mocks: function guide

Every function, what it does, and when you would use it. Code assumes
`from facade_mocks.testing import WidgetTestCase` and a test class with `plugin = "<folder>"`.

---

## 1. Writing tests: `WidgetTestCase`

| Function | What it does | Use cases |
|---|---|---|
| `plugin = "name-or-path"` | The plugin folder under test. A bare name is looked up in `$FMOCK_PLUGINS`, then in folders next to this repo. | One test file per plugin; keeping tests in the plugin's own repo (`plugin = Path(__file__).parent.parent`). |
| `self.widget(settings=None, **harness_options)` | Creates a `Harness` for the plugin's `barWidget` and closes it after the test. | Every test. Pass the shell.json entry you want to test, e.g. `self.widget({"interval": 5})`. |
| `self.assertRan(h, match, times=None)` | Asserts that a command started at least once, or exactly `times` times. The message lists what actually ran. | Checking that polling happens; catching double runs (it found Waybar Bridge's extra start-up run). |
| `plugin_path(name)` | Resolves a plugin name the same way `plugin =` does. | Helper scripts that need the folder outside a test class. |

## 2. The harness: loading and time

`Harness(plugin_dir, settings=None, *, env=None, entry_point="barWidget", module_name=None, with_manifest_defaults=False, sandbox=None, keep_sandbox=False, position="top", qml_dir=None)`

| Function | What it does | Use cases |
|---|---|---|
| `load(settle_ms=0)` | Builds the engine, places the widget in a mock bar slot and injects `bar` / `moduleName` / `settings` **after** completion, as 4.0.4 does. | Call it once you have scripted commands and files, so start-up behaviour is covered. |
| `settle()` | Processes Qt events and everything due *now*, until things are quiet. Most other calls do this for you. | After you change a property with `eval` and want the bindings to update. |
| `advance(ms)` | Moves the virtual clock forward, firing `Timer`s, `Qt.callLater` and scripted process output in order. | Polling intervals, debounces, countdowns (Lend Mode's minutes left, Later's countdown labels): an hour runs in milliseconds. |
| `now_ms` | The current virtual time. | Asserting when something happened (`p.started_at_ms`). |
| `with_manifest_defaults=True` | Merges `barWidget.defaults` into settings. **Omarchy 4.0.4 does not**, so the default is off. | Testing the "user saved the defaults" case on purpose. Leave it off to catch missing fallbacks. |
| `env={...}` | Extra environment for `Quickshell.env()` and processes. Unset names give `null`, as in the real shell. | Testing `$TERMINAL` or `$EDITOR` handling and missing-variable paths. |
| `module_name=`, `position=` | The id the bar uses and the bar edge. | Plugins with several widgets; vertical-bar layouts. |
| `close()` / `with Harness(...) as h:` | Tears down the engine and deletes the sandbox (unless `keep_sandbox=True`). | Scripts outside `WidgetTestCase`; `keep_sandbox` to inspect files after a failure. |

## 3. Reading what the widget shows

| Function | What it does | Use cases |
|---|---|---|
| `text`, `tooltip_text`, `active`, `visible`, `opacity` | The widget's visible state, read from the root (WidgetButton / BarIndicator) properties. | The main assertions: "shows 41%", "hot class makes it active", "hidden when empty". |
| `clickable` | Whether the bar would deliver a click (visible, opacity ≠ 0, interactive, pressable, not concealed). | Making sure a hidden or dimmed state is or isn't clickable. |
| `settings` | The settings object the widget currently sees. | Checking that `updateEntryInline` saved what you expected. |
| `prop(name)`, `has_prop(name)`, `set(name, value)` | Reads or writes any root property. | Internal state (`h.prop("remaining")`), forcing a state without going through the UI. |
| `eval(expr)` | Evaluates JavaScript in the widget's context and returns the result. | Calling `bar.shell.*` directly; inspecting children by id. |
| `call(name, *args)` | Calls a root function, then settles. | Exercising helpers such as `refresh()` or `parseOutput(text)`. |
| `widget` | The raw QQuickItem. | Advanced inspection with PySide6. |
| `tooltip_shown` | The tooltip text currently shown through `bar.showTooltip`, or `None`. | Hover tests for widgets that draw their own tooltips. |

## 4. Interacting

| Function | What it does | Use cases |
|---|---|---|
| `click(button="left")`, `right_click()`, `middle_click()` | Routes a press through the bar's click targets, just like the real bar. Returns `False` if the bar would ignore it. | Click actions; proving a hidden widget can't be clicked. |
| `hover(on=True)` | Enters or leaves the widget. | Tooltips, hover reveal. |
| `wheel(delta=120)` | Sends a scroll step (negative values scroll down). | Volume or brightness style widgets; Waybar `on-scroll-up/down`. |
| `update_settings(**settings)` | Replaces the shell.json entry and re-injects it, as the settings panel does. | Live reconfiguration: changing the command, the interval or the format while the widget is running. |
| `ipc(target, function, *args)` | Calls an `IpcHandler` function, like `qs ipc call target fn args`. | Testing keybind-driven features: anything a `bind = ..., exec, qs ipc call ...` line triggers. |

## 5. Scripting commands (`Process`, `bar.run`, `Util.execDetached`)

| Function | What it does | Use cases |
|---|---|---|
| `on_process(match, stdout="", stderr="", code=0, *, delay_ms=0, chunks=None, stay_running=False, real=False, respond=None)` | Scripts how a command behaves. `match` can be a program name, an argv-prefix list, a compiled regex (searched in the quoted command line) or a predicate. Later rules win. `bash -lc "cmd ..."` matches on `cmd`. | Every external command a widget runs: status scripts, `hyprctl`, `nmcli`. |
| `delay_ms=` | Output and exit arrive after virtual time has passed. | Slow commands, timeouts, "loading…" states. |
| `chunks=[(ms, "text"), ...]`, `stay_running=True` | Streams output over time and keeps the process alive. | Continuous Waybar modules, `journalctl -f`-style followers, restart-on-exit logic. |
| `code=`, `stderr=` | The exit code and error output. | Error states, `exec-if` gating. |
| `respond=lambda call: ...` | Computes the answer from the `ProcessCall`; return a string or a `Response`. | Answers that change between runs (tick 1, tick 2...); echoing arguments; stateful fakes. |
| `real=True` | Runs the real command with the sandboxed HOME / XDG folders. | Testing a plugin's own CLI end to end (the Lend Mode example runs the real `lend status --json`). |
| `Response(...)` | The same fields as `on_process`, as an object, plus `timeout_s` for real runs. | Returned from `respond=` functions. |
| Unscripted commands | Exit with 127 and record a warning, so `assert_clean()` fails. | Catching commands you forgot about. |

**Inspecting what ran**

| Function | What it does | Use cases |
|---|---|---|
| `processes` | Every `ProcessCall` (`argv`, `cmdline`, `env`, `cwd`, `pid`, `started_at_ms`, `exit_code`, `stdin`, `signals`, `killed`, `running`). | Asserting the arguments, environment and stdin a widget sends. |
| `started(match=None)`, `process(match)` | All matching calls, or the most recent one (an error if none). | `self.assertEqual(h.process("hyprctl").argv, [...])`. |
| `runs` | Command lines passed to `bar.run` / `Util.execDetached` (fire-and-forget). | Click actions such as "opens a floating terminal with `lend setup`". |
| `detached` | The detached `ProcessCall`s themselves. | Checking environment or cwd for launched apps. |
| `ProcessCall.emit_stdout(text)` | Pushes more output into a running process. | Interactive streams driven by the test. |

## 6. Files (`FileView`) and the sandbox

Each harness gets a temporary HOME with XDG config, state, cache, data and runtime folders.
`FileView` reads and writes there, file watching works, and a write outside the sandbox fails
with `saveFailed(3)` (permission denied) instead of touching your machine.

| Function | What it does | Use cases |
|---|---|---|
| `path(rel)` | A sandbox path; `~/...` means the sandbox HOME. | Building paths for assertions. |
| `write_file(rel, text)`, `write_json(rel, data)` | Creates a file before or during a test; watchers see the change. | State files written by a CLI (Later's schedule file, Lend Mode's session file); config edits while running. |
| `read_file(rel)` | Reads what the widget saved. | Checking persisted state after a click. |
| `remove_file(rel)` | Deletes a sandbox file. | The missing-file path (`loadFailed(2)`, as recorded in 4.0.4). |

## 7. The shell and bar facades

| Facade | Mock behaviour (matches 4.0.4) | Use cases |
|---|---|---|
| `bar.shell.summon / hide / toggle / isPluginOpen` | Only your own plugin id is allowed; other ids return `false`. Opening is tracked. | Panel-opening widgets; proving you can't drive another plugin. |
| `bar.shell.updateEntryInline(id, settings)` | Replaces your entry with `{id, ...settings}`, re-injects it, and returns `true` only when something changed. | "Remember last choice" widgets; settings written from a click. |
| `bar.shell.mutateShellConfig(fn)` | Returns `false` (plugins can't change global config). | Making sure you handle refusal. |
| `bar.shell.serviceFor(id)` / `firstPartyServiceFor(id)` | Records the call and returns `null`. | Fallback paths when a service is missing. |
| `bar.showTooltip / hideTooltip / requestPopout / releasePopout / registerClickTarget` | Records calls; tooltips show in `tooltip_shown`. | Custom tooltips and popouts. |
| `bar.run(cmd)` | Detached `bash -lc cmd`; appears in `runs`. | Click actions. |
| `shell_calls(kind=None)` | Lists recorded shell calls as `(kind, [target, payload, allowed])`. | Asserting what the widget asked the shell to do. |
| `qs.Commons.Style / Color / Border / Util` | Real 4.0.4 values (default theme) and real Util functions. | Layouts that depend on bar height, spacing or colours. |
| `Quickshell.env(name)` | From `env=`; unset gives `null`. | Environment-dependent behaviour. |

## 8. Checking for problems

| Function | What it does | Use cases |
|---|---|---|
| `assert_clean(allow=())` | Fails if there were QML errors, runtime TypeErrors or mock warnings (such as an unscripted command). `allow` takes regexes to ignore. | End every test with it; it catches `undefined` bindings that the real shell only logs. |
| `qml_errors()`, `warnings`, `console()` | The raw lists, and the console.log output. | Debugging a failing test. |

## 9. Command line: `bin/fmock`

| Command | What it does | Use cases |
|---|---|---|
| `fmock test [paths] [-k name] [-p pattern] [-v]` | Runs unittest discovery (defaults to `tests/`). | Local runs and CI (`bin/fmock test tests examples`). |
| `fmock load PLUGIN [--settings JSON] [--defaults] [--respond NAME=OUT] [--real NAME] [--advance MS] [--click left\|right\|middle]` | Loads one widget and prints text, tooltip, active, visible, clickable, settings, processes, runs, warnings and errors as JSON. | A quick check of a plugin with no test file; bug reports; a smoke test across many plugins. |
| `fmock lint PLUGIN` | Static checks: bare `Color.` (undefined on 4.0.4), signals the real Process doesn't have, `bar`/`settings` read in `onCompleted`, settings without fallbacks, `qs.Ui` types that aren't mocked, and the Timer import order. | Pre-commit check; reviewing community plugins. |
| `fmock diff [--snapshot F] [--deviations F] [--mock F] [--save-mock F] [--markdown F] [-v]` | Runs the probe under the mocks and compares it with a real recording. Exits non-zero on any undocumented difference. | Proving the mocks are still faithful after you change them; CI gate; upgrading Omarchy versions. |
| `fmock regen [SNAPSHOT]` | Regenerates Style.qml, Color.qml and Border.qml from a recording. | After re-recording on a new Omarchy release or theme. |

## 10. Validation: the probe and deviations

- `probe/` is a normal Omarchy plugin (`tb.facade-probe`). In the real shell it records the
  lifecycle, the shape of 24 facades (every property, function and signal), 33 behaviour cases
  (Process, FileView, Timer, env, updateEntryInline, scoping, click routing) and the order of events.
  It shows `probe ✓` in the bar (`samples/probe-in-real-bar.png`) and writes the recording after 6 s.
- `snapshots/omarchy-4.0.4.json` is that recording from Omarchy 4.0.4 (try-omarchy runtime 4.0.4-8,
  Qt 6.12, Quickshell 0.3.2).
- `snapshots/known-deviations-4.0.4.json` lists every accepted difference as a regex with a reason,
  for example: QML can't declare FileView's `loaded` as both a property and a signal.
- The self-tests in `tests/test_diff.py` break a mock on purpose (a renamed WidgetButton property, a
  changed Util function) and check that `fmock diff` catches it.

Use cases: trust (the mocks are checked against the real shell, not written from memory),
upgrades (record again on 4.1 and see exactly what changed), and contributing (a pull request that
changes a mock must keep `fmock diff` at MATCH).

## 11. Examples in this repo

- `examples/test_waybar_bridge.py` (10 tests): JSON and plain output, polling, clicks and scroll,
  alt format, hide-empty, continuous streams with restart, exec-if, Waybar signals.
- `examples/test_later.py` (8 tests): nothing scheduled, countdown labels and order, label clipping,
  the last-minute active state, file watching that survives a half-written file, no clicks while
  hidden, click actions, and shell-safe quoting of a plugin path with a quote and a space.
- `examples/test_lend_mode.py` (8 tests): the real `lend status --json` CLI in the sandbox (with a
  placeholder PIN file and no PIN): first run asks for a PIN, the ready tooltip, the default length
  from the CLI config, hidden-when-off, minutes left and click-to-unlock while lending, recovery after
  an interrupted lend, instant refresh on a session-file change, and that the widget only ever runs
  `status`.

Set `FMOCK_PLUGINS=/path/to/your/plugins` to point them at your own checkouts.
