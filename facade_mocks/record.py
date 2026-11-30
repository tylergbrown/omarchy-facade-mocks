"""Run probe/ under Facade Mocks and return its recording (same format as the real one)."""
from __future__ import annotations

import json
from pathlib import Path

from .harness import Harness, HarnessError

PROBE_DIR = Path(__file__).resolve().parent.parent / "probe"


def record_mock(probe_dir=PROBE_DIR, snapshot=None, qml_dir=None) -> dict:
    kw = {"snapshot": snapshot} if snapshot else {}
    if qml_dir:
        kw["qml_dir"] = qml_dir
    with Harness(probe_dir, **kw) as h:
        # the probe's own helper commands are harmless; run them for real inside the sandbox
        for cmd in ("mkdir", "sh", "true"):
            h.on_process(cmd, real=True)
        h.load()
        h.advance(7000)
        out = h.path("~/.local/state/facade-probe/shapes.json")
        if not out.exists():
            raise HarnessError("probe did not write its recording under mocks; QML errors: "
                               + "; ".join(h.qml_errors()[:5]))
        data = json.loads(out.read_text())
        data["recordedOn"] = {"facade-mocks": "0.1.0", "under": "mocks"}
        return data
