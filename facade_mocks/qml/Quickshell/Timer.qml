import QtQuick
import FacadeMocksHost

// Virtual-clock stand-in for QtQuick's Timer (same members). It shadows QtQuick.Timer for
// widgets that `import Quickshell` after `import QtQuick` (the usual order); ticks happen
// only when the test advances the clock, so tests never sleep.
QtObject {
  id: root
  property int interval: 1000
  property bool running: false
  property bool repeat: false
  property bool triggeredOnStart: false
  property QtObject parent: Host.parentOf(root)
  signal triggered()

  function start() { running = true }
  function stop() { running = false }
  function restart() { if (running) { running = false } running = true }

  property bool __fmArmed: false
  function __fmFire() {
    if (!running) return
    if (!repeat) running = false
    triggered()
  }
  function __fmSync() {
    if (running && !__fmArmed) {
      __fmArmed = true
      Host.timerStart(root, interval, repeat)
      if (triggeredOnStart) Qt.callLater(function() { if (root.running) root.triggered() })
    } else if (!running && __fmArmed) {
      __fmArmed = false
      Host.timerStop(root)
    }
  }
  onRunningChanged: __fmSync()
  onIntervalChanged: if (__fmArmed) { Host.timerStop(root); Host.timerStart(root, interval, repeat) }
  onRepeatChanged: if (__fmArmed) { Host.timerStop(root); Host.timerStart(root, interval, repeat) }
  function __fmOnFire(t) { if (t === root) __fmFire() }
  Component.onCompleted: { Host.timerFire.connect(__fmOnFire); __fmSync() }
  Component.onDestruction: if (__fmArmed) Host.timerStop(root)
}
