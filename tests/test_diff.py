"""The validation itself: the mocks must MATCH the recorded Omarchy 4.0.4 facades, and the diff must
catch drift (so a MATCH means something). Mutations are applied to the mock side only."""
import copy
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from facade_mocks.diff import diff, load_deviations  # noqa: E402
from facade_mocks.record import record_mock  # noqa: E402

SNAP = ROOT / "snapshots" / "omarchy-4.0.4.json"
DEVS = load_deviations(ROOT / "snapshots" / "known-deviations-4.0.4.json")


class DiffAgainstReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real = json.loads(SNAP.read_text())
        cls.mock = record_mock()

    def fails(self, mock):
        return [f"{f.area} {f.path}" for f in diff(self.real, mock, DEVS).failures]

    def test_mocks_match_recorded_4_0_4(self):
        rep = diff(self.real, self.mock, DEVS)
        self.assertEqual([f"{f.path}: {f.message}" for f in rep.failures], [])
        self.assertGreater(rep.compared["members"], 2000)
        self.assertGreaterEqual(rep.compared["behaviour_cases"], 30)

    def test_every_documented_deviation_is_used(self):
        rep = diff(self.real, self.mock, DEVS)
        import re
        used = set()
        for f in rep.findings:
            if f.level == "documented":
                for i, d in enumerate(DEVS):
                    if d["area"] == f.area and (d.get("source") == f.path or ("path" in d and re.fullmatch(d["path"], f.path))):
                        used.add(i)
        self.assertEqual(sorted(used), list(range(len(DEVS))), "a deviation entry matches nothing: remove it")

    def test_missing_member_fails(self):
        m = copy.deepcopy(self.mock)
        del m["shapes"]["widget(WidgetButton)"]["m"]["keepSpace"]
        self.assertIn("shapes widget(WidgetButton).keepSpace", self.fails(m))

    def test_extra_member_fails(self):
        m = copy.deepcopy(self.mock)
        m["shapes"]["bar(PluginBarApi)"]["m"]["runAsRoot"] = {"t": "signal"}
        self.assertIn("shapes bar(PluginBarApi).runAsRoot", self.fails(m))

    def test_kind_change_fails(self):
        m = copy.deepcopy(self.mock)
        m["shapes"]["bar.shell(PluginShellApi)"]["m"]["pluginId"] = {"t": "number", "v": 1}
        self.assertIn("shapes bar.shell(PluginShellApi).pluginId", self.fails(m))

    def test_deviation_rules_do_not_hide_real_members(self):
        m = copy.deepcopy(self.mock)
        del m["shapes"]["FileView"]["m"]["path"]                  # near the FileView rules, but real
        del m["shapes"]["Process"]["m"]["stdout"]
        del m["shapes"]["Quickshell"]["m"]["shellDir"]
        f = self.fails(m)
        for p in ("FileView.path", "Process.stdout", "Quickshell.shellDir"):
            self.assertIn(f"shapes {p}", f)

    def test_behaviour_change_fails(self):
        m = copy.deepcopy(self.mock)
        m["behaviour"]["Util.shellQuote('it''s')"]["r"] = "'it\\'s'"
        self.assertIn("behaviour Util.shellQuote('it''s')", self.fails(m))

    def test_event_order_change_fails(self):
        m = copy.deepcopy(self.mock)
        ev = m["events"]
        i, j = ev.index("watcher.fileChanged"), ev.index('watcher.loaded:"two"')
        ev[i], ev[j] = ev[j], ev[i]
        self.assertIn("events watcher FileView", self.fails(m))

    def test_lifecycle_change_fails(self):
        m = copy.deepcopy(self.mock)
        m["lifecycle"]["atCompleted"]["barIsNull"] = False          # i.e. injecting before completion
        self.assertIn("lifecycle atCompleted", self.fails(m))

    def test_broken_qml_mock_is_caught_end_to_end(self):
        tmp = Path(tempfile.mkdtemp(prefix="fmock-mutant-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        qml = tmp / "qml"
        shutil.copytree(ROOT / "facade_mocks" / "qml", qml)
        wb = qml / "qs" / "Ui" / "WidgetButton.qml"
        src = wb.read_text()
        self.assertIn("readonly property real labelWidth", src)
        wb.write_text(src.replace("readonly property real labelWidth", "readonly property real labelWidthX"))
        util = qml / "qs" / "Commons" / "Util.qml"
        src = util.read_text()
        broken = re.sub(r"function shellQuote\(value\) \{.*?\n  \}",
                        "function shellQuote(value) { return \"'\" + String(value || \"\") + \"'\" }", src, flags=re.S)
        self.assertNotEqual(broken, src)
        util.write_text(broken)
        mutant = record_mock(qml_dir=qml)
        f = self.fails(mutant)
        self.assertIn("shapes widget(WidgetButton).labelWidth", f)
        self.assertIn("shapes widget(WidgetButton).labelWidthX", f)
        self.assertIn("behaviour Util.shellQuote('it''s')", f)


if __name__ == "__main__":
    unittest.main()
