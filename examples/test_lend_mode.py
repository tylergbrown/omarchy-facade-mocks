"""Lend Mode widget (tb.lend-mode) under Facade Mocks. Uses the plugin's real `lend status --json`
(run inside the sandbox HOME), so widget and CLI are tested together. No PIN is ever created:
the CLI only checks that a PIN file exists, so the tests write a placeholder file."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from facade_mocks.testing import WidgetTestCase  # noqa: E402

PIN = "~/.config/lend-mode/pin.json"
SESSION = "~/.local/state/lend-mode/session.json"
PLACEHOLDER = json.dumps({"note": "test placeholder, not a PIN hash"})


class LendModeWidgetTest(WidgetTestCase):
    plugin = "lend-mode"

    def lend(self, settings=None, pin=True, session=None):
        h = self.widget(settings)
        if pin:
            h.write_file(PIN, PLACEHOLDER)
        if session is not None:
            h.write_json(SESSION, session)
        h.on_process("lend", real=True)        # the real CLI, sandboxed
        h.load()
        return h

    def lend_bin(self, h):
        return "'" + str(h.plugin_dir / "bin" / "lend") + "'"

    def test_first_run_asks_for_a_pin(self):
        h = self.lend(pin=False)
        self.assertEqual(h.text, "󰀉")
        self.assertEqual(h.tooltip_text, "Lend Mode: set an exit PIN first\nClick: set it up")
        h.click()
        self.assertEqual(h.runs, ["omarchy-launch-floating-terminal-with-presentation "
                                  + "'" + self.lend_bin(h).replace("'", "'\\''") + " setup'"])
        h.assert_clean()

    def test_ready_tooltip_and_start_lengths(self):
        h = self.lend({"minutes": 30, "quickMinutes": 10})
        self.assertEqual(h.tooltip_text, "Lend Mode\nClick: lend for 30 min · Right-click: 10 min")
        self.assertFalse(h.active)
        h.click()
        h.right_click()
        self.assertEqual(h.runs, [self.lend_bin(h) + " start --minutes 30", self.lend_bin(h) + " start --minutes 10"])

    def test_default_length_comes_from_the_cli_config(self):
        h = self.widget()
        h.write_file(PIN, PLACEHOLDER)
        h.write_json("~/.config/lend-mode/config.json", {"minutes": 45})
        h.on_process("lend", real=True)
        h.load()
        self.assertIn("lend for 45 min", h.tooltip_text)
        h.click()
        self.assertEqual(h.runs, [self.lend_bin(h) + " start"])    # 0 = let the CLI use its default

    def test_hidden_when_off_if_configured(self):
        h = self.lend({"showWhenOff": False})
        self.assertEqual(h.text, "")
        self.assertFalse(h.visible)

    def test_lending_shows_minutes_left_and_click_unlocks(self):
        h = self.lend(session={"phase": "active", "ends": int(time.time()) + 600 + 30, "applied": []})
        self.assertEqual(h.text, "󰀉 10m")
        self.assertTrue(h.active)
        self.assertTrue(h.tooltip_text.startswith("Lend Mode: 10 min left"))
        h.click()
        self.assertEqual(h.runs, [self.lend_bin(h) + " unlock"])

    def test_interrupted_lend_offers_recovery(self):
        h = self.lend(session={"phase": "ending", "ends": int(time.time()) - 5, "applied": ["bar"]})
        self.assertEqual(h.text, "󰀉 !")
        self.assertTrue(h.active)
        self.assertIn("lend recover", h.tooltip_text)
        h.click()
        self.assertEqual(h.runs, [self.lend_bin(h) + " recover"])

    def test_session_file_change_refreshes_at_once(self):
        h = self.lend()
        self.assertEqual(h.text, "󰀉")
        runs_before = len(h.started("lend"))
        h.write_json(SESSION, {"phase": "active", "ends": int(time.time()) + 300 + 30, "applied": []})
        h.settle()
        self.assertEqual(len(h.started("lend")), runs_before + 1)
        self.assertEqual(h.text, "󰀉 5m")
        h.remove_file(SESSION)
        h.advance(20_000)                    # the slow poll notices the end too
        self.assertEqual(h.text, "󰀉")

    def test_widget_only_ever_runs_status(self):
        h = self.lend()
        h.advance(60_000)
        self.assertEqual({tuple(p.argv[1:]) for p in h.processes}, {("status", "--json")})


if __name__ == "__main__":
    import unittest
    unittest.main()
