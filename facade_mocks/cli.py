"""fmock: the Facade Mocks command line."""
from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT = ROOT / "snapshots" / "omarchy-4.0.4.json"
DEFAULT_DEVIATIONS = ROOT / "snapshots" / "known-deviations-4.0.4.json"


def cmd_test(a):
    """Discover and run widget tests (unittest), e.g. `fmock test tests/`."""
    loader = unittest.TestLoader()
    if a.k:
        loader.testNamePatterns = [f"*{p}*" for p in a.k]
    suite = unittest.TestSuite()
    for p in a.paths or ["tests"]:
        path = Path(p).resolve()
        if path.is_file():
            sys.path.insert(0, str(path.parent))
            suite.addTests(loader.loadTestsFromName(path.stem))
        else:
            suite.addTests(loader.discover(str(path), pattern=a.pattern, top_level_dir=str(path)))
    result = unittest.TextTestRunner(verbosity=2 if a.verbose else 1).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_diff(a):
    """Run the probe under mocks and diff against a real recording."""
    from .diff import diff, load_deviations, render_markdown, render_text
    from .record import record_mock
    real = json.loads(Path(a.snapshot).read_text())
    mock = json.loads(Path(a.mock).read_text()) if a.mock else record_mock(snapshot=a.snapshot)
    if a.save_mock:
        Path(a.save_mock).write_text(json.dumps(mock, indent=1, sort_keys=True))
    rep = diff(real, mock, load_deviations(a.deviations))
    print(render_text(rep, real.get("recordedOn"), verbose=a.verbose))
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(rep, real.get("recordedOn")) + "\n")
    return 0 if rep.ok() else 1


def cmd_regen(a):
    """Regenerate the Style / Color / Border mocks from a real recording."""
    from .gen_commons import generate
    print("wrote", ", ".join(generate(a.snapshot)))
    return 0


def cmd_load(a):
    """Load one widget, optionally script commands, advance time and print what it shows."""
    from .harness import Harness
    settings = json.loads(a.settings) if a.settings else {}
    with Harness(a.plugin, settings, with_manifest_defaults=a.defaults) as h:
        for spec in a.respond or []:
            name, _, out = spec.partition("=")
            h.on_process(name, stdout=out.replace("\\n", "\n"))
        for name in a.real or []:
            h.on_process(name, real=True)
        h.load()
        h.advance(a.advance)
        for b in a.click or []:
            print(f"click {b}: {'delivered' if h.click(b) else 'ignored by the bar'}")
            h.advance(a.advance)
        print(json.dumps({
            "text": h.text, "tooltipText": h.tooltip_text, "active": h.active, "visible": h.visible,
            "clickable": h.clickable, "settings": h.settings,
            "processes": [p.cmdline for p in h.processes], "runs": h.runs,
            "warnings": h.warnings, "qmlErrors": h.qml_errors(),
        }, indent=2, ensure_ascii=False))
        return 1 if h.qml_errors() else 0


def cmd_lint(a):
    from .lint import lint
    problems = lint(a.plugin)
    for level, msg in problems:
        print(f"{level}: {msg}")
    if not problems:
        print("no problems found")
    return 1 if any(level == "error" for level, _ in problems) else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="fmock", description="Facade Mocks: test Omarchy shell plugins without a VM")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("test", help="run widget tests")
    t.add_argument("paths", nargs="*")
    t.add_argument("-k", action="append", help="only tests whose name contains this")
    t.add_argument("-p", "--pattern", default="test_*.py")
    t.add_argument("-v", "--verbose", action="store_true")
    t.set_defaults(fn=cmd_test)
    d = sub.add_parser("diff", help="diff the mocks against a real Omarchy recording")
    d.add_argument("--snapshot", default=str(DEFAULT_SNAPSHOT))
    d.add_argument("--deviations", default=str(DEFAULT_DEVIATIONS))
    d.add_argument("--mock", help="use this mock recording instead of running the probe")
    d.add_argument("--save-mock", help="also write the mock recording here")
    d.add_argument("--markdown", help="write a Markdown report here")
    d.add_argument("-v", "--verbose", action="store_true", help="list value differences too")
    d.set_defaults(fn=cmd_diff)
    r = sub.add_parser("regen", help="regenerate Style/Color/Border mocks from a recording")
    r.add_argument("snapshot", nargs="?", default=str(DEFAULT_SNAPSHOT))
    r.set_defaults(fn=cmd_regen)
    lo = sub.add_parser("load", help="load one widget and print its state")
    lo.add_argument("plugin")
    lo.add_argument("--settings", help="JSON object: the widget's shell.json entry (without id)")
    lo.add_argument("--defaults", action="store_true", help="merge manifest defaults (Omarchy does not)")
    lo.add_argument("--respond", action="append", help="NAME=STDOUT: script a command's output")
    lo.add_argument("--real", action="append", help="NAME: run this command for real (sandboxed HOME)")
    lo.add_argument("--advance", type=int, default=1000, help="virtual ms to run after load / each click")
    lo.add_argument("--click", action="append", choices=["left", "right", "middle"])
    lo.set_defaults(fn=cmd_load)
    li = sub.add_parser("lint", help="static checks for Omarchy 4.0.4 plugin pitfalls")
    li.add_argument("plugin")
    li.set_defaults(fn=cmd_lint)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
