"""Later (tb.later) under Facade Mocks: jobs.json countdown, labels, tooltip, live file watch,
malformed rewrites, click actions and shell quoting of the plugin path."""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from facade_mocks import Harness  # noqa: E402
from facade_mocks.testing import WidgetTestCase  # noqa: E402

JOBS = "~/.local/state/later/jobs.json"


def job(label, in_s, **kw):
    return {"id": label.lower().replace(" ", "-"), "label": label, "next": int(time.time()) + in_s, **kw}


class LaterTest(WidgetTestCase):
    plugin = "later"

    def test_nothing_scheduled(self):
        h = self.widget()
        h.load()
        self.assertEqual(h.text, "")
        self.assertFalse(h.visible)
        self.assertEqual(h.tooltip_text, "Later: nothing scheduled. Click to schedule.")
        h2 = self.widget({"showWhenEmpty": True})
        h2.load()
        self.assertEqual(h2.text, "󰥔")
        h.assert_clean()

    def test_countdown_label_and_order(self):
        h = self.widget()
        h.write_json(JOBS, [job("Stand up", 3 * 3600 + 120), job("Tea", 25 * 60 + 30),
                            job("Old", 60, done=True), job("Held", 30, paused=True)])
        h.load()
        self.assertEqual(h.text, "󰥔 25m · Tea")
        lines = h.tooltip_text.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith("  Tea") and lines[1].endswith("  Stand up"))
        self.assertFalse(h.active)

    def test_label_is_last_menu_segment_and_clipped(self):
        h = self.widget({"maxLabel": 10})
        h.write_json(JOBS, [job("Work > Reports > Quarterly numbers", 2 * 86400 + 3600 + 120, repeat="weekly")])
        h.load()
        self.assertEqual(h.text, "󰥔 2d 1h · Quarterly…")
        self.assertIn("↻ Work > Reports > Quarterly numbers", h.tooltip_text)
        h2 = self.widget({"showLabel": False})
        h2.write_json(JOBS, [job("Tea", 90)])
        h2.load()
        self.assertEqual(h2.text, "󰥔 1m")

    def test_active_in_the_last_minute(self):
        h = self.widget()
        h.write_json(JOBS, [job("Oven", 45)])
        h.load()
        self.assertTrue(h.active)
        self.assertRegex(h.text, r"^󰥔 4\ds · Oven$")

    def test_file_watch_picks_up_rewrites_and_survives_a_half_written_file(self):
        h = self.widget()
        h.write_json(JOBS, [job("Tea", 600)])
        h.load()
        self.assertTrue(h.text.endswith("· Tea"))
        h.write_json(JOBS, [job("Call mum", 1200)])
        h.settle()
        self.assertTrue(h.text.endswith("· Call mum"))
        h.write_file(JOBS, '[{"label": "trunc')         # mid-write: keep the last good list
        h.settle()
        self.assertTrue(h.text.endswith("· Call mum"))
        h.remove_file(JOBS)
        h.advance(20_000)                                # the 20 s re-read
        self.assertTrue(h.text.endswith("· Call mum"))   # a missing file keeps the last list too

    def test_hidden_widget_gets_no_clicks(self):
        h = self.widget()                      # nothing scheduled, showWhenEmpty false: hidden
        h.load()
        self.assertFalse(h.click())
        self.assertEqual(h.runs, [])

    def test_clicks(self):
        h = self.widget({"showWhenEmpty": True})
        h.load()
        self.assertTrue(h.click())
        h.right_click()
        h.middle_click()
        bin_ = str(h.plugin_dir / "bin" / "later")
        self.assertEqual(h.runs, ["omarchy-menu summon later", f"'{bin_}' pick", f"'{bin_}' notify-list"])

    def test_plugin_path_with_quote_and_space_is_shell_safe(self):
        odd = Path(self.widget().root) / "plugins" / "it's later"
        shutil.copytree(self.plugin_dir(), odd, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        with Harness(odd, {"showWhenEmpty": True}) as h:
            h.load()
            h.right_click()
            self.assertEqual(h.runs, ["'" + str(odd).replace("'", "'\\''") + "/bin/later' pick"])
            h.assert_clean()


if __name__ == "__main__":
    import unittest
    unittest.main()
