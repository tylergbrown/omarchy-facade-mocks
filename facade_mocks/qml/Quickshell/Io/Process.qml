import QtQuick
import FacadeMocksHost
import "fmbytes.js" as FmBytes

// Mock of Quickshell.Io.Process. Nothing is executed unless the test asks for it: the harness
// answers each start from its scripted responses (or runs it for real, sandboxed, on request).
// Event order follows the recorded 4.0.4 shell: runningChanged(true), started, stdout/stderr
// reads, parsers finish, then running=false and exited(code, status). (Real Quickshell emits
// runningChanged(false) just after exited; inside onExited `running` is already false in both.)
QtObject {
  id: root
  property bool running: false
  readonly property var processId: __fmPid
  property list<string> command: []
  property string workingDirectory: Host.path("home")
  property var environment: ({})
  property bool clearEnvironment: false
  property QtObject stdout: null
  property QtObject stderr: null
  property bool stdinEnabled: false

  signal started()
  signal exited(int exitCode, int exitStatus)
  // notify signals under their real (C++) names
  signal environmentClearChanged()
  signal stdoutParserChanged()
  signal stderrParserChanged()
  onClearEnvironmentChanged: environmentClearChanged()
  onStdoutChanged: stdoutParserChanged()
  onStderrChanged: stderrParserChanged()

  function exec(arg) {
    if (__fmActive) { Host.processKill(root); __fmActive = false; __fmPid = null; __fmFinishing = true; running = false; __fmFinishing = false }
    if (Array.isArray(arg) || (arg && typeof arg.length === "number" && typeof arg !== "string")) command = arg
    else if (arg && typeof arg === "object") {
      if (arg.command !== undefined) command = arg.command
      if (arg.environment !== undefined) environment = arg.environment
      if (arg.clearEnvironment !== undefined) clearEnvironment = arg.clearEnvironment
      if (arg.workingDirectory !== undefined) workingDirectory = arg.workingDirectory
    }
    if (running && !__fmActive) __fmStart()
    else running = true
  }
  function signal(sig) { if (__fmActive) Host.processSignal(root, Number(sig)) }
  function write(data) { if (__fmActive && stdinEnabled) Host.processWrite(root, String(data)) }
  function startDetached() { Host.processDetached(root, __fmArgv(), environment, clearEnvironment, workingDirectory) }
  function postReload() {}

  property var __fmPid: null
  property bool __fmActive: false
  property bool __fmFinishing: false
  function __fmArgv() {
    var out = []
    var c = command || []
    for (var i = 0; i < c.length; i++) out.push(String(c[i]))
    return out
  }
  function __fmStart() {
    var argv = __fmArgv()
    if (argv.length === 0) {
      Host.warn("Process started with an empty command; real Quickshell refuses to start it")
      __fmFinishing = true; running = false; __fmFinishing = false
      return
    }
    __fmActive = true
    __fmPid = Host.processStart(root, argv, environment, clearEnvironment, workingDirectory, stdinEnabled)
  }
  function __fmFeed(parser, chunk) { if (parser && typeof parser.__fmFeed === "function") parser.__fmFeed(chunk) }
  function __fmEnd(parser) { if (parser && typeof parser.__fmEnd === "function") parser.__fmEnd() }
  function __fmOnEvent(target, pid, kind, a, b) {
    if (target !== root || pid !== __fmPid) return
    if (kind === "started") started()
    else if (kind === "stdout") __fmFeed(stdout, a)
    else if (kind === "stderr") __fmFeed(stderr, a)
    else if (kind === "exit") {
      __fmEnd(stdout); __fmEnd(stderr)
      __fmActive = false
      __fmPid = null
      __fmFinishing = true; running = false; __fmFinishing = false
      exited(Number(a), Number(b))
    }
  }
  onRunningChanged: {
    if (__fmFinishing) return
    if (running && !__fmActive) __fmStart()
    else if (!running && __fmActive) Host.processKill(root)
  }
  Component.onCompleted: {
    Host.processEvent.connect(__fmOnEvent)
    if (running && !__fmActive) __fmStart()
  }
  Component.onDestruction: if (__fmActive) Host.processKill(root)
}
