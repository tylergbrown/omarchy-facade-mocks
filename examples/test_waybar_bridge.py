"""Waybar Bridge (tb.waybar-bridge) under Facade Mocks: polling, JSON/plain output, clicks, scroll,
alt format, hide-empty, continuous streams with restart, exec-if gating and Waybar signals."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from facade_mocks.testing import WidgetTestCase  # noqa: E402

BASE = {"command": "battery-status", "interval": 5, "format": "{}", "hideEmpty": True}


class WaybarBridgeTest(WidgetTestCase):
    plugin = "waybar-bridge"

    def test_json_output_sets_text_tooltip_and_active(self):
        h = self.widget({**BASE, "returnType": "json"})
        h.on_process("battery-status", stdout='{"text": "41%", "tooltip": "on battery", "class": "warning"}\n')
        h.load()
        self.assertEqual(h.text, "41%")
        self.assertEqual(h.tooltip_text, "on battery")
        self.assertTrue(h.active)                       # "warning" is a hot class
        self.assertEqual(h.process("battery-status").argv[:2], ["bash", "-lc"])
        h.assert_clean()

    def test_plain_output_lines_text_tooltip_class(self):
        h = self.widget(BASE)
        h.on_process("battery-status", stdout="88%\nfully charged\nok\n")
        h.load()
        self.assertEqual((h.text, h.tooltip_text, h.active), ("88%", "fully charged", False))

    def test_polls_on_interval_using_the_virtual_clock(self):
        h = self.widget(BASE)
        n = {"i": 0}

        def answer(call):
            n["i"] += 1
            return f"tick {n['i']}"
        h.on_process("battery-status", respond=answer)
        h.load()
        self.assertEqual(h.text, "tick 1")             # the poll Timer's triggeredOnStart
        # Finding: settings arrive after the widget completes (recorded 4.0.4 lifecycle), so `cmd`
        # changes "" -> "battery-status" and onCmdChanged queues one extra run 150 ms later.
        h.advance(150)
        self.assertEqual(h.text, "tick 2")
        h.advance(4849)
        self.assertEqual(h.text, "tick 2")
        h.advance(1)                                   # t = 5000: the interval tick
        self.assertEqual(h.text, "tick 3")
        h.advance(10_000)
        self.assertEqual(h.text, "tick 5")
        self.assertRan(h, "battery-status", times=5)

    def test_clicks_and_scroll_run_their_commands_then_refresh(self):
        h = self.widget({**BASE, "onClick": "pavucontrol", "onRightClick": "notify-send right",
                         "onMiddleClick": "notify-send middle", "onScrollUp": "pamixer -i 5", "onScrollDown": "pamixer -d 5"})
        h.on_process("battery-status", stdout="50%")
        h.load()
        before = len(h.started("battery-status"))
        self.assertTrue(h.click())
        h.right_click()
        h.middle_click()
        h.wheel(120)
        h.wheel(-120)
        self.assertEqual(h.runs, ["pavucontrol", "notify-send right", "notify-send middle", "pamixer -i 5", "pamixer -d 5"])
        self.assertEqual(h.detached[0], ["bash", "-lc", "pavucontrol"])      # bar.run -> Util.execDetached
        h.advance(150)                                                          # Waybar re-runs after a click
        self.assertEqual(len(h.started("battery-status")), before + 1)

    def test_format_alt_toggles_on_click_when_there_is_no_on_click(self):
        h = self.widget({**BASE, "returnType": "json", "format": "{percentage}%", "formatAlt": "{text} left"})
        h.on_process("battery-status", stdout='{"text": "2h10", "percentage": 77}')
        h.load()
        self.assertEqual(h.text, "77%")
        h.click()
        self.assertEqual(h.text, "2h10 left")
        h.click()
        self.assertEqual(h.text, "77%")
        self.assertEqual(h.runs, [])

    def test_hide_empty_and_keep_space(self):
        h = self.widget(BASE)
        h.on_process("battery-status", stdout="")
        h.load()
        self.assertFalse(h.visible)
        h2 = self.widget({**BASE, "hideEmpty": False, "onClick": "x"})
        h2.on_process("battery-status", stdout="")
        h2.load()
        self.assertTrue(h2.visible)            # keeps its slot...
        self.assertEqual(h2.opacity, 0)        # ...but paints nothing,
        self.assertFalse(h2.click())           # and the 4.0.4 bar ignores clicks on a 0-opacity target

    def test_continuous_stream_updates_per_line_and_restarts_after_exit(self):
        h = self.widget({**BASE, "interval": -1, "restartInterval": 2})
        h.on_process("setpriv", stay_running=True)
        h.load()
        stream = h.process("setpriv")
        self.assertEqual(stream.argv[:4], ["setpriv", "--pdeathsig", "TERM", "bash"])
        stream.emit_stdout("one\ntw")
        h.settle()
        self.assertEqual(h.text, "one")
        stream.emit_stdout("o\n")
        h.settle()
        self.assertEqual(h.text, "two")
        stream.exit(1)
        h.advance(1999)
        self.assertEqual(len(h.started("setpriv")), 1)
        h.advance(1)
        self.assertEqual(len(h.started("setpriv")), 2)     # restarted after restartInterval

    def test_exec_if_gate_hides_the_module_while_it_fails(self):
        h = self.widget({**BASE, "execIf": "test -e /sys/class/power_supply/BAT0"})
        gate = {"code": 1}
        h.on_process("test", respond=lambda call: __import__("facade_mocks").Response(code=gate["code"]))
        h.on_process("battery-status", stdout="66%")
        h.load()
        self.assertEqual(h.text, "")
        self.assertEqual(h.started("battery-status"), [])
        gate["code"] = 0
        h.advance(5000)
        self.assertEqual(h.text, "66%")

    def test_waybar_signal_file_triggers_a_refresh(self):
        h = self.widget({**BASE, "interval": 0, "signal": 8})
        h.on_process("battery-status", stdout="first")
        h.load()
        h.advance(150)
        self.assertEqual(h.text, "first")
        h.on_process("battery-status", stdout="second")
        h.write_file(h.env["XDG_RUNTIME_DIR"] + "/waybar-bridge/signal-8", "1")   # what `waybar-bridge signal 8` does
        h.settle()
        self.assertEqual(h.text, "second")

    def test_minimal_entry_without_manifest_defaults(self):
        # Omarchy 4.0.4 passes only the shell.json entry: no "format", "interval" or "hideEmpty" here
        h = self.widget({"command": "battery-status"})
        h.on_process("battery-status", stdout="12%")
        h.load()
        self.assertEqual(h.settings, {"command": "battery-status"})
        self.assertEqual(h.text, "12%")
        h.assert_clean()


if __name__ == "__main__":
    import unittest
    unittest.main()
