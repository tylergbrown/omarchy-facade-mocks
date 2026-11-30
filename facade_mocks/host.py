"""The Python side of the mocks: the `Host` singleton every mock QML type talks to.

One Host exists per QML engine (per Harness). It owns the virtual clock, the event queue, the
scripted process responses, the sandboxed files and every recorded call. Tests normally use it
through :class:`facade_mocks.Harness`, not directly.
"""
from __future__ import annotations

import hashlib
import heapq
import itertools
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal, Slot

FILE_NOT_FOUND = 2      # Quickshell FileViewError values
PERMISSION_DENIED = 3
NOT_A_FILE = 4
UNKNOWN = 1


def _plain(value):
    """QJSValue / QVariant → plain Python."""
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


@dataclass
class Response:
    """What a mocked process does when it starts.

    stdout / stderr / code: delivered together after `delay_ms` (virtual time).
    chunks: [(at_ms, "stdout"|"stderr", text), ...] for streaming output.
    stay_running: do not exit by itself (a stream); stop it with call.exit() or running=false.
    real: actually run the command (sandboxed env, real time, 30 s timeout).
    """
    stdout: str = ""
    stderr: str = ""
    code: int = 0
    delay_ms: int = 0
    chunks: list | None = None
    stay_running: bool = False
    real: bool = False
    timeout_s: float = 30.0


@dataclass
class ProcessCall:
    argv: list
    env: dict
    clear_env: bool
    cwd: str
    pid: int
    started_at_ms: int
    detached: bool = False
    obj: Any = None
    host: Any = None
    exit_code: int | None = None
    stdin: list = field(default_factory=list)
    signals: list = field(default_factory=list)
    killed: bool = False

    @property
    def running(self) -> bool:
        return not self.detached and self.exit_code is None

    @property
    def cmdline(self) -> str:
        return shlex.join(self.argv)

    def emit_stdout(self, text: str):
        self.host._schedule(0, lambda: self.host._deliver(self, "stdout", text))

    def emit_stderr(self, text: str):
        self.host._schedule(0, lambda: self.host._deliver(self, "stderr", text))

    def exit(self, code: int = 0, status: int = 0):
        self.host._schedule(0, lambda: self.host._finish(self, code, status))


def _matches(match, argv: list) -> bool:
    if callable(match) and not isinstance(match, (str, re.Pattern)):
        return bool(match(argv))
    if isinstance(match, re.Pattern):
        return bool(match.search(shlex.join(argv)))
    if isinstance(match, (list, tuple)):
        return list(argv[: len(match)]) == [str(m) for m in match]
    m = str(match)
    if not argv:
        return False
    if os.path.basename(argv[0]) == m or argv[0] == m:
        return True
    # `bash -lc "<command>"` (what bar.run / Util.execDetached produce): match the command's first word
    if len(argv) >= 3 and os.path.basename(argv[0]) in ("bash", "sh") and argv[1] in ("-c", "-lc"):
        try:
            words = shlex.split(argv[2])
        except ValueError:
            words = argv[2].split()
        return bool(words) and (os.path.basename(words[0]) == m or words[0] == m)
    return False


class Host(QObject):
    processEvent = Signal(QObject, int, str, "QVariant", "QVariant")
    fileEvent = Signal(QObject, str, "QVariant")
    timerFire = Signal(QObject)
    ipcInvoke = Signal(QObject, str, "QVariant")

    def __init__(self, sandbox: dict, env: dict, warn_cb: Callable[[str], None] | None = None):
        super().__init__()
        self.sandbox = sandbox            # name -> path (home, stateDir, ...)
        self._env = dict(env)
        self.now_ms = 0                   # virtual clock (ms since harness start)
        self._queue: list = []            # heap of (due, seq, fn)
        self._seq = itertools.count()
        self._timers: dict = {}           # id(obj) -> (obj, seq)
        self._pids = itertools.count(41000)
        self._responders: list = []       # (match, Response | callable)
        self.processes: list[ProcessCall] = []
        self._by_obj: dict = {}           # id(obj) -> ProcessCall
        self.detached: list[list] = []
        self.calls: list[tuple] = []      # (kind, args)
        self.warnings: list[str] = []
        self._stubs_warned: set = set()
        self._watches: dict = {}          # id(obj) -> (obj, path, signature)
        self._ipc: dict = {}              # target -> obj
        self._ipc_result = None
        self.tooltip_visible = False
        self.tooltip_text = ""
        self.tooltips: list[str] = []
        self.open_panels: set = set()
        self.load_errors: list[str] = []
        self.launch_ms = time.time() * 1000
        self._warn_cb = warn_cb

    # ---------------------------------------------------------------- environment / misc
    @Slot(str, result="QVariant")
    def env(self, name):
        return self._env.get(name)

    @Slot(str, result=str)
    def path(self, name):
        return str(self.sandbox.get(name, ""))

    @Slot(result=int)
    def pid(self):
        return os.getpid()

    @Slot(result=float)
    def launchTimeMs(self):
        return float(self.launch_ms)

    @Slot(int, int, result=bool)
    def hasVersion(self, major, minor):
        return (0, 3) >= (major, minor)

    @Slot(int, int, result=bool)
    def hasQtVersion(self, major, minor):
        return (6, 12) >= (major, minor)

    @Slot(QObject, result=QObject)
    def parentOf(self, obj):
        return obj.parent() if obj is not None else None

    @Slot(str, "QVariant")
    def record(self, kind, args):
        self.calls.append((kind, _plain(args)))

    @Slot(str)
    def warn(self, msg):
        self._warning(msg)

    @Slot(str)
    def stub(self, name):
        if name not in self._stubs_warned:
            self._stubs_warned.add(name)
            self._warning(f"{name}() is a stub in Facade Mocks (returns undefined)")

    @Slot(str)
    def loadError(self, source):
        self.load_errors.append(source)

    def _warning(self, msg):
        self.warnings.append(msg)
        if self._warn_cb:
            self._warn_cb(msg)

    # ---------------------------------------------------------------- scheduling / clock
    def _schedule(self, delay_ms, fn):
        heapq.heappush(self._queue, (self.now_ms + max(0, int(delay_ms)), next(self._seq), fn))

    def next_due(self):
        return self._queue[0][0] if self._queue else None

    def run_due(self) -> bool:
        """Run everything due at or before now. Returns True if anything ran."""
        ran = False
        while self._queue and self._queue[0][0] <= self.now_ms:
            _, _, fn = heapq.heappop(self._queue)
            fn()
            ran = True
        return ran

    # ---------------------------------------------------------------- timers
    @Slot(QObject, int, bool)
    def timerStart(self, obj, interval, repeat):
        token = next(self._seq)
        self._timers[id(obj)] = (obj, token)
        interval = max(0, int(interval))

        def fire():
            cur = self._timers.get(id(obj))
            if not cur or cur[1] != token:
                return
            if repeat:
                self._schedule(max(1, interval), fire)
            else:
                self._timers.pop(id(obj), None)
            self.timerFire.emit(obj)
        self._schedule(interval, fire)

    @Slot(QObject)
    def timerStop(self, obj):
        self._timers.pop(id(obj), None)

    # ---------------------------------------------------------------- processes
    def respond(self, match, response):
        self._responders.insert(0, (match, response))

    def _response_for(self, call: ProcessCall) -> Response:
        for match, resp in self._responders:
            if _matches(match, call.argv):
                if callable(resp) and not isinstance(resp, Response):
                    resp = resp(call)
                    if isinstance(resp, str):
                        resp = Response(stdout=resp)
                return resp or Response()
        self._warning(f"unscripted process {call.cmdline!r}: answered with exit 127 "
                      f"(script it with h.on_process(...))")
        return Response(stderr=f"fmock: no scripted response for {call.cmdline}\n", code=127)

    def _real_env(self, call: ProcessCall):
        base = {} if call.clear_env else dict(self._env)
        base.update({str(k): str(v) for k, v in (call.env or {}).items() if v is not None})
        return base

    @Slot(QObject, "QVariant", "QVariant", bool, str, bool, result=int)
    def processStart(self, obj, argv, env, clear, cwd, stdin):
        call = ProcessCall(argv=[str(a) for a in _plain(argv) or []], env=_plain(env) or {}, clear_env=clear,
                           cwd=cwd, pid=next(self._pids), started_at_ms=self.now_ms, obj=obj, host=self)
        self.processes.append(call)
        self._by_obj[id(obj)] = call
        # the real start is asynchronous: runningChanged(true) is seen before started()
        self._schedule(0, lambda: self.processEvent.emit(call.obj, call.pid, "started", None, None)
                       if call.exit_code is None else None)
        resp = self._response_for(call)
        if resp.real:
            try:
                cp = subprocess.run(call.argv, env=self._real_env(call), cwd=cwd or None, capture_output=True,
                                    text=True, timeout=resp.timeout_s)
                resp = Response(stdout=cp.stdout, stderr=cp.stderr, code=cp.returncode, delay_ms=resp.delay_ms)
            except FileNotFoundError:
                resp = Response(stderr=f"{call.argv[0]}: not found\n", code=127)
            except subprocess.TimeoutExpired:
                self._warning(f"real process timed out: {call.cmdline}")
                resp = Response(code=124)
        if resp.chunks:
            last = 0
            for at, stream, text in resp.chunks:
                last = max(last, at)
                self._schedule(at, lambda s=stream, t=text: self._deliver(call, s, t))
            if not resp.stay_running:
                self._schedule(last + resp.delay_ms, lambda: self._finish(call, resp.code, 0))
        elif resp.stay_running:
            if resp.stdout:
                self._schedule(resp.delay_ms, lambda: self._deliver(call, "stdout", resp.stdout))
        else:
            def done():
                if resp.stdout:
                    self._deliver(call, "stdout", resp.stdout)
                if resp.stderr:
                    self._deliver(call, "stderr", resp.stderr)
                self._finish(call, resp.code, 0)
            self._schedule(resp.delay_ms, done)
        return call.pid

    def _deliver(self, call, stream, text):
        if call.exit_code is None:
            self.processEvent.emit(call.obj, call.pid, stream, text, None)

    def _finish(self, call, code, status):
        if call.exit_code is not None:
            return
        call.exit_code = code
        if self._by_obj.get(id(call.obj)) is call:
            self._by_obj.pop(id(call.obj), None)
        self.processEvent.emit(call.obj, call.pid, "exit", code, status)

    @Slot(QObject)
    def processKill(self, obj):
        call = self._by_obj.get(id(obj))
        if call:
            call.killed = True
            # Quickshell terminates the child; it exits as a crash (status 1). Code approximated as 15.
            self._schedule(0, lambda: self._finish(call, 15, 1))

    @Slot(QObject, int)
    def processSignal(self, obj, sig):
        call = self._by_obj.get(id(obj))
        if call:
            call.signals.append(sig)

    @Slot(QObject, str)
    def processWrite(self, obj, data):
        call = self._by_obj.get(id(obj))
        if call:
            call.stdin.append(data)

    @Slot(QObject, "QVariant", "QVariant", bool, str)
    def processDetached(self, obj, argv, env, clear, cwd):
        argv = [str(a) for a in _plain(argv) or []]
        self.detached.append(argv)
        self.processes.append(ProcessCall(argv=argv, env=_plain(env) or {}, clear_env=clear, cwd=cwd,
                                          pid=next(self._pids), started_at_ms=self.now_ms, detached=True, host=self))

    @Slot("QVariant")
    def execDetached(self, context):
        ctx = _plain(context)
        if isinstance(ctx, dict):
            argv = [str(a) for a in ctx.get("command", [])]
        else:
            argv = [str(a) for a in (ctx or [])]
        self.detached.append(argv)
        self.processes.append(ProcessCall(argv=argv, env={}, clear_env=False, cwd="", pid=next(self._pids),
                                          started_at_ms=self.now_ms, detached=True, host=self))

    # ---------------------------------------------------------------- files
    def _inside_sandbox(self, path: str) -> bool:
        root = Path(self.sandbox["root"]).resolve()
        try:
            Path(path).resolve().relative_to(root)
            return True
        except ValueError:
            return False

    @staticmethod
    def _read(path: str):
        p = Path(path)
        if not p.exists():
            return False, FILE_NOT_FOUND, ""
        if p.is_dir():
            return False, NOT_A_FILE, ""
        try:
            return True, 0, p.read_text(encoding="utf-8", errors="replace")
        except PermissionError:
            return False, PERMISSION_DENIED, ""
        except OSError:
            return False, UNKNOWN, ""

    @Slot(QObject, str)
    def fileLoad(self, obj, path):
        def load():
            ok, err, text = self._read(path)
            if ok:
                self.fileEvent.emit(obj, "loaded", text)
            else:
                self.fileEvent.emit(obj, "loadFailed", err)
        self._schedule(0, load)

    @Slot(str, result="QVariant")
    def fileReadNow(self, path):
        ok, err, text = self._read(path)
        return {"ok": ok, "error": err, "text": text}

    def _write(self, path, text):
        if not self._inside_sandbox(path):
            self._warning(f"FileView write outside the sandbox blocked: {path}")
            return PERMISSION_DENIED
        p = Path(path)
        if not p.parent.is_dir():
            return FILE_NOT_FOUND
        try:
            tmp = p.with_name(p.name + ".fmock-tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, p)
            return 0
        except OSError:
            return UNKNOWN

    @Slot(QObject, str, str)
    def fileWrite(self, obj, path, text):
        err = self._write(path, text)
        self.calls.append(("FileView.setText", [path, text]))
        if err:
            self._schedule(0, lambda: self.fileEvent.emit(obj, "saveFailed", err))
        else:
            # recorded 4.0.4 order: watchers of the file hear fileChanged before the writer's saved
            def saved():
                self.poll_watches()
                self.fileEvent.emit(obj, "saved", None)
            self._schedule(0, saved)

    @Slot(QObject, str, str)
    def fileWriteNow(self, obj, path, text):
        self.fileWrite(obj, path, text)

    @staticmethod
    def _signature(path):
        try:
            data = Path(path).read_bytes()
            return hashlib.sha1(data).hexdigest()
        except OSError:
            return None

    @Slot(QObject, str)
    def fileWatch(self, obj, path):
        if path:
            self._watches[id(obj)] = (obj, path, self._signature(path))
        else:
            self._watches.pop(id(obj), None)

    def poll_watches(self) -> bool:
        changed = False
        for key, (obj, path, sig) in list(self._watches.items()):
            now = self._signature(path)
            if now != sig:
                self._watches[key] = (obj, path, now)
                self.fileEvent.emit(obj, "changed", None)
                changed = True
        return changed

    # ---------------------------------------------------------------- IPC / shell / bar
    @Slot(QObject, str, bool)
    def ipcRegister(self, obj, target, enabled):
        for t, o in list(self._ipc.items()):
            if o is obj:
                del self._ipc[t]
        if target and enabled:
            self._ipc[target] = obj

    @Slot(QObject, bool, "QVariant")
    def ipcResult(self, obj, ok, value):
        self._ipc_result = (ok, _plain(value))

    def ipc_call(self, target, fn, args):
        obj = self._ipc.get(target)
        if obj is None:
            raise LookupError(f"no enabled IpcHandler with target {target!r} (have: {sorted(self._ipc)})")
        self._ipc_result = None
        self.ipcInvoke.emit(obj, fn, list(args))
        if self._ipc_result is None:
            raise RuntimeError("IpcHandler did not answer")
        ok, value = self._ipc_result
        if not ok:
            raise RuntimeError(f"ipc {target}.{fn} failed: {value}")
        return value

    @Slot(str, str, str, str, result=bool)
    def shellCall(self, kind, target, payload, owner):
        allowed = target == owner
        self.calls.append((f"shell.{kind}", [target, payload, allowed]))
        if not allowed:
            return False
        if kind == "summon":
            self.open_panels.add(target)
        elif kind == "hide":
            self.open_panels.discard(target)
        elif kind == "toggle":
            self.open_panels.symmetric_difference_update({target})
        elif kind == "isPluginOpen":
            return target in self.open_panels
        return True

    @Slot(bool, str)
    def tooltip(self, visible, text):
        self.tooltip_visible = visible
        self.tooltip_text = text if visible else ""
        if visible:
            self.tooltips.append(text)
