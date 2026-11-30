"""unittest helpers for widget tests."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from .harness import Harness


def plugin_path(name: str, env: str = "FMOCK_PLUGINS") -> Path:
    """Find a plugin checkout: $FMOCK_PLUGINS/<name>, else a sibling of this repo."""
    bases = [os.environ.get(env)] if os.environ.get(env) else []
    bases.append(str(Path(__file__).resolve().parent.parent.parent))
    for b in bases:
        p = Path(b) / name
        if (p / "manifest.json").is_file():
            return p
    raise unittest.SkipTest(f"plugin {name!r} not found (set ${env} to the folder holding your plugin checkouts)")


class WidgetTestCase(unittest.TestCase):
    """Subclass, set `plugin` (a path or a name for plugin_path), and use self.widget(...)."""
    plugin: str | Path = ""

    def plugin_dir(self) -> Path:
        p = Path(self.plugin)
        return p if (p / "manifest.json").is_file() else plugin_path(str(self.plugin))

    def widget(self, settings=None, **kw) -> Harness:
        h = Harness(self.plugin_dir(), settings, **kw)
        self.addCleanup(h.close)
        return h

    def assertRan(self, h: Harness, match, times: int | None = None):
        n = len(h.started(match))
        if times is None:
            self.assertGreater(n, 0, f"{match!r} never started; started: {[p.cmdline for p in h.processes]}")
        else:
            self.assertEqual(n, times, f"{match!r} started {n}x, expected {times}x")
