import QtQuick
import FacadeMocksHost

// Mock of Quickshell.Io.IpcHandler. The test calls h.ipc(target, function, args...) the way
// `qs ipc call <target> <function> <args>` would; functions you declare here are invoked.
QtObject {
  id: root
  property bool enabled: true
  property string target: ""
  function onSignalTriggered(signal, value) {}
  function postReload() {}

  function __fmOnInvoke(t, fn, args) {
    if (t !== root) return
    if (typeof root[fn] !== "function") { Host.ipcResult(root, false, "no function " + fn); return }
    try {
      var r = root[fn].apply(root, args || [])
      Host.ipcResult(root, true, r === undefined ? null : r)
    } catch (e) {
      Host.ipcResult(root, false, String(e))
    }
  }
  function __fmSync() { Host.ipcRegister(root, target, enabled) }
  onTargetChanged: __fmSync()
  onEnabledChanged: __fmSync()
  Component.onCompleted: { Host.ipcInvoke.connect(__fmOnInvoke); __fmSync() }
  Component.onDestruction: Host.ipcRegister(root, "", false)
}
