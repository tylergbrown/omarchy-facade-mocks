import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Introspect.js" as I

// Facade Probe: records the API surface a third-party bar widget can reach, once in the
// real shell and once under Facade Mocks; `fmock diff` compares the two JSON files.
WidgetButton {
  id: root

  property string moduleName: ""
  property var settings: ({})

  text: done ? "probe ✓" : "probe…"
  tooltipText: "Facade Probe: " + (done ? "wrote " + outPath : "recording")
  property bool done: false

  readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || (Quickshell.env("HOME") + "/.local/state")) + "/facade-probe"
  readonly property string outPath: stateDir + "/shapes.json"
  readonly property string pluginDir: {
    var u = String(Qt.resolvedUrl("."))
    return u.indexOf("file://") === 0 ? decodeURIComponent(u.slice(7)) : u
  }

  // ---- lifecycle: what is already set when the widget completes vs. later
  property var atCompleted: null
  property int barChanges: 0
  property int settingsChanges: 0
  property int moduleNameChanges: 0
  onBarChanged: barChanges++
  onSettingsChanged: settingsChanges++
  onModuleNameChanged: moduleNameChanges++
  Component.onCompleted: {
    atCompleted = {
      barIsNull: bar === null || bar === undefined,
      moduleName: moduleName,
      settingsKeys: Object.keys(settings || {}).sort()
    }
    kick.start()
  }

  // ---- throwaway instances of every Io type and the bar Ui types (never started / shown)
  Process { id: pProc }
  StdioCollector { id: pColl }
  SplitParser { id: pSplit }
  FileView { id: pFile; printErrors: false }
  IpcHandler { id: pIpc; target: "facadeProbe"; enabled: false }
  Timer { id: pTimer }
  BarWidget { id: pBarWidget; visible: false }
  BarIconButton { id: pIconButton; visible: false }
  BarIndicator { id: pIndicator; visible: false }

  function rel(s) { return String(s).split(root.pluginDir).join("<PLUGIN_DIR>/") .split("<PLUGIN_DIR>//").join("<PLUGIN_DIR>/") }

  function behaviour() {
    var cases = {
      "Util.shellQuote('it''s')": function() { return Util.shellQuote("it's") },
      "Util.shellQuote('')": function() { return Util.shellQuote("") },
      "Util.shellQuote(null)": function() { return Util.shellQuote(null) },
      "Util.shellQuote(0)": function() { return Util.shellQuote(0) },
      "Util.parseModuleJson(json lines)": function() { return Util.parseModuleJson('junk\n{"text":"a","class":"active"}') },
      "Util.parseModuleJson(plain)": function() { return Util.parseModuleJson("  hello  ") },
      "Util.parseModuleJson('')": function() { return Util.parseModuleJson("") },
      "Util.wheelSteps(0,240)": function() { return Util.wheelSteps(0, 240) },
      "Util.wheelSteps(60,-30)": function() { return Util.wheelSteps(60, -30) },
      "Util.wheelSteps(100,30)": function() { return Util.wheelSteps(100, 30) },
      "Util.clamp('x',1,5)": function() { return Util.clamp("x", 1, 5) },
      "Util.clamp(9,1,5)": function() { return Util.clamp(9, 1, 5) },
      "Util.clampAlpha(-1)": function() { return Util.clampAlpha(-1) },
      "Util.fileUrl('/a b/c#d')": function() { return Util.fileUrl("/a b/c#d") },
      "Util.fileUrl('')": function() { return Util.fileUrl("") },
      "Util.isPlainObject([])": function() { return Util.isPlainObject([]) },
      "Util.isPlainObject({})": function() { return Util.isPlainObject({}) },
      "Util.canonicalWidgetId(null)": function() { return Util.canonicalWidgetId(null) },
      "Util.cloneJson(undefined)": function() { return Util.cloneJson(undefined) },
      "Util.decodeBase64('aGk=')": function() { return Util.decodeBase64("aGk=") },
      "Util.decodeBase64('%%%')": function() { return Util.decodeBase64("%%%") },
      "Util.normalizeLayout(sample)": function() { return Util.normalizeLayout({ left: ["a", { id: "b", x: 1 }, { x: 2 }, 5], right: "no" }) },
      "Util.alpha('#ff0000',0.5)": function() { return String(Util.alpha("#ff0000", 0.5)) },
      "Util.alpha(null,2)": function() { return String(Util.alpha(null, 2)) },
      "Style.spaceReal(10)": function() { return Style.spaceReal(10) },
      "Style.space(10)": function() { return Style.space(10) },
      "Qt.resolvedUrl('bin/x')": function() { return root.rel(String(Qt.resolvedUrl("bin/x")).replace("file://", "")) },
      "typeof Quickshell.env('HOME')": function() { return typeof Quickshell.env("HOME") },
      "Quickshell.env('FACADE_PROBE_UNSET')": function() { return Quickshell.env("FACADE_PROBE_UNSET") },
      "Color.foreground (unqualified)": function() { return String(Color.foreground) },
      "Commons.Color.foreground": function() { return String(Commons.Color.foreground) },
      "Date.now writable": function() { var d = Object.getOwnPropertyDescriptor(Date, "now"); return d ? d.writable : null },
      "widget.visible (empty text, no keepSpace)": function() { return pIconButton.visible }
    }
    var out = {}
    for (var k in cases) out[k] = I.call(cases[k])
    return out
  }

  function record() {
    var shell = bar ? bar.shell : null
    var rec = {
      format: 1,
      lifecycle: {
        atCompleted: atCompleted,
        atRecord: { barIsNull: bar === null || bar === undefined, moduleName: moduleName,
                    settings: JSON.parse(JSON.stringify(settings || {})),
                    barChanges: barChanges, settingsChanges: settingsChanges, moduleNameChanges: moduleNameChanges }
      },
      shapes: {
        "widget(WidgetButton)": I.describe(root, 1),
        "bar(PluginBarApi)": I.describe(bar, 1),
        "bar.layoutConfig": I.describe(bar ? bar.layoutConfig : null, 2),
        "bar.shell(PluginShellApi)": I.describe(shell, 1),
        "bar.shell.bar(PluginBarStateApi)": I.describe(shell ? shell.bar : null, 1),
        "bar.shell.barConfig": I.describe(shell ? shell.barConfig : null, 2),
        "bar.shell.idleConfig": I.describe(shell ? shell.idleConfig : null, 2),
        "Util": I.describe(Util, 1),
        "Style": I.describe(Style, 2),
        "Color": I.describe(Color, 2),
        "Border": I.describe(Border, 1),
        // unqualified Color resolves to Qt's own Color helpers on Qt 6.12; plugins need the alias
        "Commons.Color": I.describe(Commons.Color, 2),
        "Commons.Style": I.describe(Commons.Style, 1),
        "Commons.Util": I.describe(Commons.Util, 1),
        "Quickshell": I.describe(Quickshell, 1),
        "Process": I.describe(pProc, 1),
        "StdioCollector": I.describe(pColl, 1),
        "SplitParser": I.describe(pSplit, 1),
        "FileView": I.describe(pFile, 1),
        "IpcHandler": I.describe(pIpc, 1),
        "Timer": I.describe(pTimer, 1),
        "BarWidget": I.describe(pBarWidget, 1),
        "BarIconButton": I.describe(pIconButton, 1),
        "BarIndicator": I.describe(pIndicator, 1)
      },
      behaviour: behaviour()
    }
    return JSON.stringify(rec, null, 1)
  }

  Timer { id: kick; interval: 3000; onTriggered: mk.running = true }
  Process {
    id: mk
    command: ["mkdir", "-p", root.stateDir]
    onExited: { out.setText(root.record()); root.done = true }
  }
  FileView { id: out; path: root.outPath; printErrors: true }
}
