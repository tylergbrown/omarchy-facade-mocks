import json
import tempfile
import textwrap
from pathlib import Path

HEADER = """import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
"""


def make_plugin(body: str, pid: str = "test.fixture", root: str | None = None, defaults=None) -> Path:
    """Write a throwaway bar-widget plugin whose Widget.qml is HEADER + body."""
    d = Path(root or tempfile.mkdtemp(prefix="fmock-fixture-")) / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps({
        "schemaVersion": 1, "id": pid, "name": "Fixture", "version": "0.0.1", "kinds": ["bar-widget"],
        "entryPoints": {"barWidget": "Widget.qml"},
        "barWidget": {"displayName": "Fixture", "defaults": defaults or {}}}))
    (d / "Widget.qml").write_text(HEADER + textwrap.dedent(body))
    return d
