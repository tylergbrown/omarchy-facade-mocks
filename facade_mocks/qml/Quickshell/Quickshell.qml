pragma Singleton
import QtQuick
import FacadeMocksHost

// Mock of the Quickshell singleton (quickshell 0.3.2). Paths point into the test sandbox;
// env() reads the harness environment and returns null for unset names, like the real one.
QtObject {
  id: root
  readonly property string appId: "org.quickshell"
  readonly property string shellDir: Host.path("shellDir")
  readonly property string shellRoot: Host.path("shellDir")
  readonly property string configDir: Host.path("shellDir")
  readonly property string cacheDir: Host.path("cacheDir")
  readonly property string dataDir: Host.path("dataDir")
  readonly property string stateDir: Host.path("stateDir")
  readonly property string shellId: "facade-mocks"
  readonly property string instanceId: "fmock0001"
  readonly property int processId: Host.pid()
  readonly property var launchTime: new Date(Host.launchTimeMs())
  readonly property list<QtObject> screens: []
  property string workingDirectory: Host.path("home")
  property string clipboardText: ""
  property bool watchFiles: false

  signal lastWindowClosed()
  signal reloadCompleted()
  signal reloadFailed(string errorString)

  function env(name) { var v = Host.env(String(name)); return v === undefined ? null : v }
  function execDetached(context) { Host.execDetached(context) }
  function reload(hard) { Host.record("Quickshell.reload", [hard === true]) }
  function inhibitReloadPopup() {}
  function shellPath(p) { return shellDir + "/" + p }
  function configPath(p) { return configDir + "/" + p }
  function cachePath(p) { return cacheDir + "/" + p }
  function dataPath(p) { return dataDir + "/" + p }
  function statePath(p) { return stateDir + "/" + p }
  function iconPath(icon, check) { return check === true ? "" : "image://icon/" + icon }
  function hasThemeIcon(icon) { return false }
  function hasVersion(major, minor, features) { return Host.hasVersion(Number(major), Number(minor || 0)) }
  function hasQtVersion(major, minor) { return Host.hasQtVersion(Number(major), Number(minor || 0)) }
}
