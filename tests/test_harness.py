"""Facade Mocks' own behaviour, each case tied to what the real Omarchy 4.0.4 shell does
(recorded by the probe or read from the 4.0.4 sources)."""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_mocks import Harness, HarnessError, Response  # noqa: E402
from helpers import make_plugin  # noqa: E402


class Base(unittest.TestCase):
    def plugin(self, body, **kw):
        d = make_plugin(body, **kw)
        self.addCleanup(shutil.rmtree, d.parent, True)
        return d

    def harness(self, body, settings=None, **kw):
        h = Harness(self.plugin(body), settings, **kw)
        self.addCleanup(h.close)
        return h


class Injection(Base):
    BODY = """
    WidgetButton {
      property string moduleName: ""
      property var settings: ({})
      property var seen: null
      text: "x"
      Component.onCompleted: seen = { bar: bar === null, name: moduleName, keys: Object.keys(settings) }
    }
    """

    def test_bar_moduleName_settings_arrive_after_completion(self):
        h = self.harness(self.BODY, {"a": 1})
        h.load()
        self.assertEqual(h.prop("seen"), {"bar": True, "name": "", "keys": []})
        self.assertEqual(h.prop("moduleName"), "test.fixture")
        self.assertEqual(h.prop("settings"), {"a": 1})
        self.assertTrue(h.eval("bar.pluginId === 'test.fixture' && bar.shell.pluginId === 'test.fixture'"))

    def test_manifest_defaults_are_not_merged(self):
        h = Harness(self.plugin(self.BODY, defaults={"d": 5}), {})
        self.addCleanup(h.close)
        h.load()
        self.assertEqual(h.settings, {})
        h2 = Harness(self.plugin(self.BODY, defaults={"d": 5}), {}, with_manifest_defaults=True)
        self.addCleanup(h2.close)
        h2.load()
        self.assertEqual(h2.settings, {"d": 5})

    def test_only_declared_properties_are_injected(self):
        h = self.harness("Item { property var bar: null }")
        h.load()
        self.assertTrue(h.eval("bar !== null"))
        self.assertFalse(h.has_prop("settings"))

    def test_update_entry_inline_reinjects_own_entry_only(self):
        h = self.harness(self.BODY, {"a": 1})
        h.load()
        self.assertTrue(h.eval("bar.shell.updateEntryInline('test.fixture', {a: 2, b: 3})"))
        h.settle()
        self.assertEqual(h.settings, {"a": 2, "b": 3})
        self.assertFalse(h.eval("bar.shell.updateEntryInline('omarchy.clock', {x: 1})"))
        self.assertFalse(h.eval("bar.shell.updateEntryInline('test.fixture', {a: 2, b: 3})"))   # unchanged

    def test_shell_scoping_summon_toggle_isopen(self):
        h = self.harness(self.BODY)
        h.load()
        self.assertFalse(h.eval("bar.shell.summon('omarchy.menu', '{}')"))
        self.assertTrue(h.eval("bar.shell.summon('test.fixture', '{\"a\":1}')"))
        self.assertTrue(h.eval("bar.shell.isPluginOpen('test.fixture')"))
        h.eval("bar.shell.toggle('test.fixture', '')")
        self.assertFalse(h.eval("bar.shell.isPluginOpen('test.fixture')"))
        self.assertFalse(h.eval("bar.shell.mutateShellConfig(function(c) {})"))
        self.assertEqual([k for k, _ in h.shell_calls()][:2], ["shell.summon", "shell.summon"])

    def test_quickshell_env_and_qualified_color(self):
        h = self.harness("""
        Item {
          property var unset: Quickshell.env("NOPE_NOT_SET")
          property string home: Quickshell.env("HOME")
          property var bare: Color.foreground
          property string aliased: String(Commons.Color.foreground)
        }""", env={"X": "1"})
        h.load()
        self.assertIsNone(h.prop("unset"))
        self.assertEqual(h.prop("home"), str(h.home))
        self.assertIsNone(h.prop("bare"))                # 4.0.4 / Qt 6.12: bare `Color` is Qt's, not the palette
        self.assertEqual(h.prop("aliased"), "#a9b1d6")


class Clicks(Base):
    BODY = """
    WidgetButton {
      property var log: []
      text: "btn"
      onPressed: function(b) { log = log.concat([b]) }
    }"""

    def test_buttons_and_hide_tooltip(self):
        h = self.harness(self.BODY)
        h.load()
        self.assertTrue(h.hover())
        self.assertEqual(h.tooltip_shown, "")
        h.set("tooltipText", "hello")
        h.hover(False)
        h.hover(True)
        self.assertEqual(h.tooltip_shown, "hello")
        self.assertTrue(h.click("left"))
        self.assertIsNone(h.tooltip_shown)               # triggerPress hides the tooltip first
        h.click("right")
        h.click("middle")
        self.assertEqual(h.prop("log"), [1, 2, 4])

    def test_bar_ignores_clicks_like_moduleTargetClickable(self):
        for prop, value in (("interactive", False), ("pressable", False), ("concealed", True), ("text", "")):
            with self.subTest(prop=prop):
                h = self.harness(self.BODY)
                h.load()
                h.set(prop, value)
                self.assertFalse(h.click())
                self.assertEqual(h.prop("log"), [])

    def test_dimmed_still_clicks_and_wheel(self):
        h = self.harness(self.BODY + "\n")
        h.load()
        h.set("dimmed", True)
        self.assertAlmostEqual(h.opacity, 0.45)
        self.assertTrue(h.click())
        self.assertTrue(h.wheel(-120))


class Processes(Base):
    BODY = """
    Item {
      property var events: []
      function ev(e) { events = events.concat([e]) }
      Process {
        id: p
        objectName: "p"
        command: ["tool", "--json"]
        stdout: StdioCollector { id: out; onStreamFinished: ev("out:" + out.text) }
        stderr: SplitParser { onRead: function(l) { ev("err:" + l) } }
        onStarted: ev("started")
        onExited: function(code, status) { ev("exit:" + code + ":" + status + ":" + running) }
      }
      function go() { p.running = true }
      function stop() { p.running = false }
      function again(cmd) { p.exec(cmd) }
    }"""

    def test_scripted_output_and_order(self):
        h = self.harness(self.BODY)
        h.on_process("tool", stdout='{"ok": true}', stderr="w1\nw2\n", code=2)
        h.load()
        h.call("go")
        # a waitForEnd collector finishes at stream end, after line-split reads (as recorded in 4.0.4)
        self.assertEqual(h.prop("events"), ["started", "err:w1", "err:w2", 'out:{"ok": true}', "exit:2:0:false"])
        self.assertEqual(h.process("tool").argv, ["tool", "--json"])

    def test_unscripted_command_fails_loudly(self):
        h = self.harness(self.BODY)
        h.load()
        h.call("go")
        self.assertEqual(h.prop("events")[-1], "exit:127:0:false")
        self.assertTrue(any("unscripted process 'tool --json'" in w for w in h.warnings))

    def test_delay_and_stream_and_stop(self):
        h = self.harness(self.BODY)
        h.on_process("tool", stdout="late", delay_ms=500)
        h.load()
        h.call("go")
        h.advance(499)
        self.assertEqual(h.prop("events"), ["started"])
        h.advance(1)
        self.assertEqual(h.prop("events")[-1], "exit:0:0:false")
        h.on_process("tool", stay_running=True)
        h.call("go")
        self.assertTrue(h.process("tool").running)
        h.call("stop")
        self.assertEqual(h.prop("events")[-1], "exit:15:1:false")
        self.assertTrue(h.process("tool").killed)

    def test_exec_restart_ignores_the_old_runs_exit(self):
        h = self.harness(self.BODY)
        h.on_process("tool", stay_running=True)
        h.on_process("other", stdout="o", code=0)
        h.load()
        h.call("go")
        h.call("again", ["other", "x"])
        self.assertEqual(h.prop("events")[-1], "exit:0:0:false")
        self.assertEqual([e for e in h.prop("events") if e.startswith("exit")], ["exit:0:0:false"])

    def test_respond_function_and_real(self):
        h = self.harness(self.BODY)
        h.on_process("tool", respond=lambda call: Response(stdout=" ".join(call.argv[1:]), code=0))
        h.load()
        h.call("go")
        self.assertIn("out:--json", h.prop("events"))
        h2 = self.harness(self.BODY.replace('["tool", "--json"]', '["sh", "-c", "echo $HOME"]'))
        h2.on_process("sh", real=True)
        h2.load()
        h2.call("go")
        self.assertIn(f"out:{h2.home}\n", h2.prop("events"))    # real runs see the sandbox HOME

    def test_bar_run_goes_through_execDetached(self):
        h = self.harness("WidgetButton { text: 'r'; onPressed: bar.run('notify-send hi') }")
        h.load()
        h.click()
        self.assertEqual(h.runs, ["notify-send hi"])
        self.assertEqual(h.detached, [["bash", "-lc", "notify-send hi"]])
        self.assertEqual(h.processes, [])


class Clock(Base):
    def test_virtual_timers(self):
        h = self.harness("""
        Item {
          property int ticks: 0
          property int once: 0
          Timer { id: rep; interval: 1000; repeat: true; running: true; onTriggered: ticks++ }
          Timer { id: one; interval: 250; running: true; triggeredOnStart: true; onTriggered: once++ }
          function slower() { rep.interval = 5000 }
        }""")
        h.load()
        self.assertEqual(h.prop("once"), 1)            # triggeredOnStart
        h.advance(250)
        self.assertEqual(h.prop("once"), 2)
        h.advance(10_000)
        self.assertEqual((h.prop("ticks"), h.prop("once")), (10, 2))
        h.call("slower")
        h.advance(4999)
        self.assertEqual(h.prop("ticks"), 10)
        h.advance(1)
        self.assertEqual(h.prop("ticks"), 11)
        self.assertEqual(h.now_ms, 15250)


class Files(Base):
    BODY = """
    Item {
      property var events: []
      function ev(e) { events = events.concat([e]) }
      FileView {
        id: f
        path: Quickshell.env("HOME") + "/state/data.json"
        watchChanges: true
        printErrors: false
        onLoaded: ev("loaded:" + text())
        onLoadFailed: function(e) { ev("failed:" + e) }
        onFileChanged: { ev("changed"); reload() }
        onSaved: ev("saved")
        onSaveFailed: function(e) { ev("saveFailed:" + e) }
      }
      function save(t) { f.setText(t) }
      function retarget(p) { f.path = p }
    }"""

    def test_missing_then_created_then_written(self):
        h = self.harness(self.BODY)
        h.load()
        self.assertEqual(h.prop("events"), ["failed:2"])
        h.write_file("~/state/data.json", "v1")
        h.settle()
        self.assertEqual(h.prop("events")[-2:], ["changed", "loaded:v1"])
        h.call("save", "v2")
        self.assertEqual(h.read_file("~/state/data.json"), "v2")
        self.assertIn("saved", h.prop("events"))

    def test_writes_outside_the_sandbox_are_blocked(self):
        h = self.harness(self.BODY)
        h.load()
        h.call("retarget", "/tmp/fmock-should-never-exist.txt")
        h.call("save", "nope")
        self.assertEqual(h.prop("events")[-1], "saveFailed:3")
        self.assertFalse(Path("/tmp/fmock-should-never-exist.txt").exists())
        self.assertTrue(any("outside the sandbox" in w for w in h.warnings))


class Ipc(Base):
    def test_ipc_call(self):
        h = self.harness("""
        Item {
          property string last: ""
          IpcHandler { target: "fixture"; function refresh(): void { last = "refreshed" }
                       function echo(s: string): string { return "got " + s } }
        }""")
        h.load()
        h.ipc("fixture", "refresh")
        self.assertEqual(h.prop("last"), "refreshed")
        self.assertEqual(h.ipc("fixture", "echo", "hi"), "got hi")
        with self.assertRaises(LookupError):
            h.ipc("nobody", "x")


class Errors(Base):
    def test_load_error_is_reported(self):
        with self.assertRaises(HarnessError) as cm:
            h = self.harness("WidgetButton { text: NoSuchType.x; Rectangle2 {} }")
            h.load()
        self.assertIn("Rectangle2", str(cm.exception))

    def test_assert_clean_catches_runtime_type_errors(self):
        h = self.harness("WidgetButton { text: 'a'; onPressed: undefinedThing.call() }")
        h.load()
        h.click()
        with self.assertRaises(HarnessError):
            h.assert_clean()


if __name__ == "__main__":
    unittest.main()
