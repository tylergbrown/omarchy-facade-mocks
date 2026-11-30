"""Harness: load one Omarchy bar widget under Facade Mocks and drive it from a Python test.

    from facade_mocks import Harness
    with Harness("path/to/my-plugin", settings={"minutes": 30}) as h:
        h.on_process("lend", stdout='{"active": false}')
        h.load()
        h.advance(3000)
        assert h.text == "󰀉"
        h.click()
        assert h.runs[-1].endswith(" start --minutes 30")
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QByteArray, QUrl, Qt, QtMsgType, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6 import QtQuick  # noqa: E402,F401  (registers the QQuickItem converter)
from PySide6.QtQml import QJSValue, QQmlComponent, QQmlEngine, QQmlExpression, qmlRegisterSingletonType  # noqa: E402

from .host import Host, ProcessCall, Response, _plain  # noqa: E402

QML_DIR = Path(__file__).resolve().parent / "qml"
SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "snapshots"
DEFAULT_SNAPSHOT = SNAPSHOT_DIR / "omarchy-4.0.4.json"

BUTTONS = {"left": Qt.LeftButton, "right": Qt.RightButton, "middle": Qt.MiddleButton}

_app = None
_current = None          # the Harness whose engine is being created (singleton factory needs it)
_registered = False
_messages: list = []


def _message_handler(mode, context, message):
    _messages.append((mode, message, context.file or "", context.line))


def _ensure_app():
    global _app, _registered
    if _app is None:
        _app = QGuiApplication.instance() or QGuiApplication([])
        qInstallMessageHandler(_message_handler)
    if not _registered:
        def factory(engine):
            if _current is None:
                raise RuntimeError("FacadeMocksHost requested outside a Harness")
            return _current.host
        qmlRegisterSingletonType(Host, "FacadeMocksHost", 1, 0, "Host", factory)
        _registered = True
    return _app


class HarnessError(AssertionError):
    pass


class Harness:
    """One sandboxed bar widget. Use as a context manager (cleans up the sandbox)."""

    def __init__(self, plugin_dir, settings: dict | None = None, *, env: dict | None = None,
                 entry_point: str = "barWidget", module_name: str | None = None,
                 with_manifest_defaults: bool = False, snapshot=DEFAULT_SNAPSHOT,
                 sandbox: str | None = None, keep_sandbox: bool = False, position: str = "top",
                 qml_dir=None):
        self.plugin_dir = Path(plugin_dir).resolve()
        self.qml_dir = Path(qml_dir).resolve() if qml_dir else QML_DIR
        self.manifest = json.loads((self.plugin_dir / "manifest.json").read_text())
        self.plugin_id = self.manifest["id"]
        self.module_name = module_name or self.plugin_id
        ep = (self.manifest.get("entryPoints") or {}).get(entry_point)
        if not ep:
            raise HarnessError(f"{self.plugin_id}: manifest has no entryPoints.{entry_point}")
        self.entry_file = (self.plugin_dir / ep).resolve()
        if not self.entry_file.is_file():
            raise HarnessError(f"{self.plugin_id}: entry point {ep} not found")
        settings = dict(settings or {})
        if with_manifest_defaults:
            # NOT what Omarchy 4.0.4 does (it passes only the layout entry); opt-in convenience
            merged = dict((self.manifest.get("barWidget") or {}).get("defaults") or {})
            merged.update(settings)
            settings = merged
        self.entry = {"id": self.module_name, **settings}
        self.position = position
        self.snapshot = json.loads(Path(snapshot).read_text()) if snapshot else None

        self._own_sandbox = sandbox is None
        root = Path(sandbox) if sandbox else Path(tempfile.mkdtemp(prefix="fmock-"))
        self.root = root
        self.home = root / "home" / "omarchy"
        dirs = {
            "root": root, "home": self.home,
            "shellDir": root / "usr" / "share" / "omarchy" / "shell",
            "cacheDir": self.home / ".cache" / "quickshell",
            "dataDir": self.home / ".local" / "share" / "quickshell",
            "stateDir": self.home / ".local" / "state" / "quickshell",
            "runtime": root / "run" / "user" / "1000",
        }
        for d in dirs.values():
            Path(d).mkdir(parents=True, exist_ok=True)
        (self.home / ".config" / "omarchy").mkdir(parents=True, exist_ok=True)
        self.keep_sandbox = keep_sandbox
        base_env = {
            "HOME": str(self.home), "USER": "omarchy", "LOGNAME": "omarchy", "SHELL": "/bin/bash",
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
            "XDG_RUNTIME_DIR": str(dirs["runtime"]), "XDG_SESSION_TYPE": "wayland",
            "XDG_CURRENT_DESKTOP": "Hyprland", "WAYLAND_DISPLAY": "wayland-1",
            "HYPRLAND_INSTANCE_SIGNATURE": "fmock",
        }
        base_env.update(env or {})
        self.env = {k: v for k, v in base_env.items() if v is not None}
        self.host = Host({k: str(v) for k, v in dirs.items()}, self.env)
        self.engine = None
        self.slot = None
        self._messages_start = 0

    # ------------------------------------------------------------------ lifecycle
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        global _current
        if self.slot is not None:
            self.slot.deleteLater()
            self.slot = None
        if self.engine is not None:
            self.engine.collectGarbage()
            self.engine.deleteLater()
            self.engine = None
            for _ in range(3):
                _app.processEvents()
        if _current is self:
            _current = None
        if self._own_sandbox and not self.keep_sandbox:
            shutil.rmtree(self.root, ignore_errors=True)

    def _bar_values(self):
        vals = {}
        if self.snapshot:
            m = self.snapshot["shapes"].get("bar(PluginBarApi)", {}).get("m", {})
            for k in ("foreground", "barForeground", "background", "urgent", "fontFamily", "barSize"):
                if k in m and "v" in m[k]:
                    vals[k] = m[k]["v"]
        vals["position"] = self.position
        return vals

    def load(self, settle_ms: int = 0):
        """Create the engine, load the widget into a mock bar slot and let injection happen."""
        global _current
        _ensure_app()
        if self.engine is not None:
            raise HarnessError("load() called twice")
        _current = self
        self._messages_start = len(_messages)
        self.engine = QQmlEngine()
        self.engine.addImportPath(str(self.qml_dir))
        self.engine.warnings.connect(self._on_warnings)
        self._qml_warnings = []
        comp = QQmlComponent(self.engine)
        comp.setData(QByteArray(b"import FacadeMocks\nSlot {}\n"), QUrl.fromLocalFile(str(self.qml_dir / "_slot_root.qml")))
        if comp.isError():
            raise HarnessError("mock slot failed to compile:\n" + comp.errorString())
        layout = {"left": [], "center": [], "right": [self.entry]}
        self.slot = comp.createWithInitialProperties({
            "pluginId": self.plugin_id,
            "moduleName": self.module_name,
            "entry": self.entry,
            "barValues": self._bar_values(),
            "layout": layout,
            "source": QUrl.fromLocalFile(str(self.entry_file)),
        })
        if self.slot is None:
            raise HarnessError("mock slot failed:\n" + comp.errorString())
        QQmlEngine.setObjectOwnership(self.slot, QQmlEngine.ObjectOwnership.CppOwnership)
        self._component = comp
        self.settle()
        if self.widget is None:
            raise HarnessError(f"{self.plugin_id}: widget failed to load:\n" + "\n".join(self.qml_errors() or self._qml_warnings))
        if settle_ms:
            self.advance(settle_ms)
        return self

    def _on_warnings(self, warnings):
        for w in warnings:
            self._qml_warnings.append(w.toString())

    # ------------------------------------------------------------------ time
    def settle(self, rounds: int = 50):
        """Process Qt events and everything due now, until quiet."""
        for _ in range(rounds):
            _app.processEvents()
            _app.sendPostedEvents(None, 0)
            busy = self.host.poll_watches()
            busy = self.host.run_due() or busy
            _app.processEvents()
            if not busy and (self.host.next_due() is None or self.host.next_due() > self.host.now_ms):
                break
        return self

    def advance(self, ms: int):
        """Move the virtual clock forward, firing Timers and scripted process output on the way."""
        target = self.host.now_ms + int(ms)
        self.settle()
        while True:
            nxt = self.host.next_due()
            if nxt is None or nxt > target:
                break
            self.host.now_ms = max(self.host.now_ms, nxt)
            self.settle()
        self.host.now_ms = target
        self.settle()
        return self

    @property
    def now_ms(self):
        return self.host.now_ms

    # ------------------------------------------------------------------ widget access
    @property
    def widget(self):
        return self.slot.property("activeItem") if self.slot is not None else None

    def eval(self, expr: str):
        """Evaluate a JS/QML expression in the widget's scope (ids and properties visible)."""
        ctx = self.engine.contextForObject(self.widget)
        e = QQmlExpression(ctx, self.widget, expr)
        value, undefined = e.evaluate()
        if e.hasError():
            raise HarnessError(f"eval({expr!r}): {e.error().toString()}")
        return None if undefined else _plain(value)

    def prop(self, name):
        return self.eval(name)

    def set(self, name, value):
        self.widget.setProperty(name, value)
        self.settle()

    def call(self, name, *args):
        """Call a function declared on the widget (or a dotted path, e.g. 'status.restart')."""
        r = self.eval(f"({name})({', '.join(json.dumps(a) for a in args)})")
        self.settle()
        return r

    @property
    def text(self):
        return self.prop("text")

    @property
    def tooltip_text(self):
        return self.prop("tooltipText")

    @property
    def active(self):
        return self.prop("active")

    @property
    def visible(self):
        return bool(self.widget.property("visible"))

    @property
    def opacity(self):
        return float(self.widget.property("opacity"))

    @property
    def settings(self):
        return self.prop("settings") if self.has_prop("settings") else None

    def has_prop(self, name):
        return self.eval(f"{json.dumps(name)} in this")

    @property
    def clickable(self):
        return bool(self._slot_call("__fmClickable", self.widget))

    def _slot_call(self, fn, *args):
        js = self.engine.toScriptValue(self.slot)
        conv = [self.engine.toScriptValue(a) if not isinstance(a, QJSValue) else a for a in args]
        r = js.property(fn).callWithInstance(js, conv)
        if r.isError():
            raise HarnessError(f"{fn}: {r.toString()}")
        return _plain(r)

    # ------------------------------------------------------------------ input
    def click(self, button: str = "left") -> bool:
        """Click the widget as the bar delivers it. Returns False if the bar would ignore it."""
        ok = self._slot_call("__fmClick", int(BUTTONS[button].value if hasattr(BUTTONS[button], "value") else BUTTONS[button]))
        self.settle()
        return bool(ok)

    def right_click(self):
        return self.click("right")

    def middle_click(self):
        return self.click("middle")

    def hover(self, on: bool = True) -> bool:
        ok = self.eval(f"typeof __fmHover === 'function' ? __fmHover({json.dumps(on)}) : false")
        self.settle()
        return bool(ok)

    def wheel(self, delta: int = 120) -> bool:
        ok = self.eval(f"typeof __fmWheel === 'function' ? __fmWheel({int(delta)}) : (wheelMoved({int(delta)}), true)")
        self.settle()
        return bool(ok)

    def update_settings(self, **settings):
        """Change the widget's shell.json entry (what the settings panel does) and re-inject."""
        entry = {"id": self.module_name, **settings}
        self.entry = entry
        self.slot.setProperty("entry", entry)
        self.settle()

    def ipc(self, target, function, *args):
        """Like `qs ipc call <target> <function> <args...>`."""
        r = self.host.ipc_call(target, function, [str(a) for a in args])
        self.settle()
        return r

    # ------------------------------------------------------------------ processes
    def on_process(self, match, stdout: str = "", stderr: str = "", code: int = 0, *, delay_ms: int = 0,
                   chunks=None, stay_running: bool = False, real: bool = False, respond=None):
        """Script what a command does. `match`: a program name, an argv prefix list, a compiled regex
        (searched in the shell-quoted command line) or a predicate. Later rules win.
        `respond`: a function(ProcessCall) -> Response | str, for computed answers."""
        if respond is not None:
            self.host.respond(match, respond)
        else:
            self.host.respond(match, Response(stdout=stdout, stderr=stderr, code=code, delay_ms=delay_ms,
                                              chunks=chunks, stay_running=stay_running, real=real))
        return self

    @property
    def processes(self) -> list[ProcessCall]:
        return [p for p in self.host.processes if not p.detached]

    def started(self, match=None) -> list[ProcessCall]:
        from .host import _matches
        return [p for p in self.processes if match is None or _matches(match, p.argv)]

    def process(self, match) -> ProcessCall:
        """The most recent started process matching `match`."""
        found = self.started(match)
        if not found:
            raise HarnessError(f"no process matching {match!r} was started; started: "
                               f"{[p.cmdline for p in self.processes]}")
        return found[-1]

    @property
    def runs(self) -> list[str]:
        """Commands the widget passed to bar.run(), in order."""
        return [a[0] for k, a in self.host.calls if k == "bar.run"]

    @property
    def detached(self) -> list[list]:
        """argv lists given to Quickshell.execDetached (bar.run and Util.execDetached land here)."""
        return list(self.host.detached)

    def shell_calls(self, kind=None):
        return [(k, a) for k, a in self.host.calls if k.startswith("shell.") and (kind is None or k == f"shell.{kind}")]

    @property
    def tooltip_shown(self):
        return self.host.tooltip_text if self.host.tooltip_visible else None

    # ------------------------------------------------------------------ files
    def path(self, rel: str) -> Path:
        """A path inside the sandbox; '~' means the sandbox HOME."""
        if rel.startswith("~"):
            return self.home / rel[1:].lstrip("/")
        p = Path(rel)
        return p if p.is_absolute() and str(p).startswith(str(self.root)) else self.root / rel.lstrip("/")

    def write_file(self, rel: str, text: str) -> Path:
        p = self.path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def write_json(self, rel: str, data) -> Path:
        return self.write_file(rel, json.dumps(data))

    def read_file(self, rel: str) -> str:
        return self.path(rel).read_text()

    def remove_file(self, rel: str):
        p = self.path(rel)
        if p.exists():
            p.unlink()

    # ------------------------------------------------------------------ diagnostics
    def console(self):
        """console.log/warn/error lines from QML since load()."""
        return [m for _, m, _, _ in _messages[self._messages_start:]]

    def qml_errors(self):
        out = list(getattr(self, "_qml_warnings", []))
        for mode, msg, f, line in _messages[self._messages_start:]:
            if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg) and (
                    "qml" in f or ".qml" in msg or "TypeError" in msg or "ReferenceError" in msg):
                out.append(f"{msg}")
        return out

    @property
    def warnings(self):
        return list(self.host.warnings)

    def assert_clean(self, allow=()):
        """Fail if QML reported errors (binding errors, TypeErrors, missing types) since load()."""
        errs = [e for e in self.qml_errors() if not any(re.search(a, e) for a in allow)]
        if errs:
            raise HarnessError("QML errors:\n  " + "\n  ".join(dict.fromkeys(errs)))
