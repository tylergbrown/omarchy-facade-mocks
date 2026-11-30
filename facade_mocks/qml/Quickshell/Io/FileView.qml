import QtQuick
import FacadeMocksHost
import "fmbytes.js" as FmBytes

// Mock of Quickshell.Io.FileView over the test sandbox's real files. Matches the recorded 4.0.4
// behaviour: setting `path` starts an async load (loaded / loadFailed(2) when missing), setText
// writes then emits saved, and with watchChanges any change to the file (the test writing it,
// another FileView, a process) emits fileChanged; call reload() to read the new contents.
// Real FileView also has a read-only `loaded` property; QML can only declare the signal here.
QtObject {
  id: root
  property string path: ""
  property bool preload: true
  property bool blockLoading: false
  property bool blockAllReads: false
  property bool printErrors: true
  property bool watchChanges: false
  property bool atomicWrites: true
  property bool blockWrites: false
  property QtObject adapter: null

  property string __path: path
  readonly property string __text: __fmText
  readonly property var __data: FmBytes.bytes(__fmText)
  property bool __preload: preload
  property bool __blockLoading: blockLoading
  property bool __blockAllReads: blockAllReads
  property bool __printErrors: printErrors

  signal loaded()
  signal loadFailed(int error)
  signal saved()
  signal saveFailed(int error)
  signal fileChanged()
  signal adapterUpdated()
  // notify signals under their real (C++) names; text/data are functions, these say they changed
  signal textChanged()
  signal dataChanged()
  signal internalTextChanged()
  signal internalDataChanged()
  signal loadedOrAsyncChanged()
  on__FmTextChanged: { internalTextChanged(); internalDataChanged(); textChanged(); dataChanged() }

  function text() {
    if (!__fmLoadedOnce && path !== "" && (blockLoading || blockAllReads)) __fmSyncRead()
    return __fmText
  }
  function data() { return FmBytes.bytes(text()) }
  function reload() { if (path !== "") Host.fileLoad(root, path) }
  function waitForJob() { return true }
  function writeAdapter() {}
  function setText(value) {
    if (path === "") { Host.warn("FileView.setText with an empty path"); return }
    if (blockWrites) Host.fileWriteNow(root, path, String(value))
    else Host.fileWrite(root, path, String(value))
    __fmText = String(value)
    __fmLoadedOnce = true
  }
  function setData(value) { setText(String(value)) }

  property string __fmText: ""
  property bool __fmLoadedOnce: false
  function __fmSyncRead() {
    var r = Host.fileReadNow(path)
    __fmText = r.ok ? r.text : ""
    __fmLoadedOnce = true
  }
  function __fmOnEvent(target, kind, a) {
    if (target !== root) return
    if (kind === "loaded") { __fmText = String(a); __fmLoadedOnce = true; loaded() }
    else if (kind === "loadFailed") {
      __fmText = ""
      if (printErrors) Host.warn("FileView: read of " + path + " failed (" + a + ")")
      loadFailed(Number(a))
    }
    else if (kind === "saved") saved()
    else if (kind === "saveFailed") saveFailed(Number(a))
    else if (kind === "changed") fileChanged()
  }
  function __fmSync() {
    Host.fileWatch(root, watchChanges ? path : "")
    if (path !== "" && preload) Host.fileLoad(root, path)
    else if (path === "") __fmText = ""
  }
  onPathChanged: if (__fmReady) __fmSync()
  onWatchChangesChanged: if (__fmReady) Host.fileWatch(root, watchChanges ? path : "")
  property bool __fmReady: false
  Component.onCompleted: {
    Host.fileEvent.connect(__fmOnEvent)
    __fmReady = true
    __fmSync()
  }
  Component.onDestruction: Host.fileWatch(root, "")
}
