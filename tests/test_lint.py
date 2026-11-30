import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_mocks.lint import lint  # noqa: E402
from helpers import make_plugin  # noqa: E402


class Lint(unittest.TestCase):
    def test_flags_each_pitfall(self):
        d = make_plugin("""
        WidgetButton {
          property var settings: ({})
          // Color.foreground in a comment is fine
          foreground: Color.foreground
          text: settings.label
          Component.onCompleted: bar.run("x")
          Process { onStdoutChanged: {} }
          Toggle {}
        }""", defaults={"label": "hi"})
        self.addCleanup(shutil.rmtree, d.parent, True)
        msgs = [f"{level}: {m}" for level, m in lint(d)]
        joined = "\n".join(msgs)
        self.assertEqual(len([m for m in msgs if "bare `Color.`" in m]), 1)
        self.assertIn("Widget.qml:12: settings read without a fallback", joined)
        self.assertIn("Component.onCompleted reads bar/settings", joined)
        self.assertIn("Process has no such signal", joined)
        self.assertIn("qs.Ui.Toggle is not mocked", joined)
        self.assertIn("not merge them into `settings`", joined)

    def test_clean_widget(self):
        d = make_plugin("""
        WidgetButton {
          property var settings: ({})
          function setting(n, f) { var v = settings ? settings[n] : undefined; return v === undefined ? f : v }
          foreground: Commons.Color.foreground
          text: setting("label", "")
        }""")
        self.addCleanup(shutil.rmtree, d.parent, True)
        self.assertEqual(lint(d), [])

    def test_manifest_errors(self):
        d = make_plugin("Item {}")
        self.addCleanup(shutil.rmtree, d.parent, True)
        (d / "Widget.qml").unlink()
        self.assertIn(("error", "manifest: entry point Widget.qml does not exist"), lint(d))


if __name__ == "__main__":
    unittest.main()
