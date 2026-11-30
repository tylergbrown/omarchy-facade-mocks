import QtQuick
import "fmbytes.js" as FmBytes

// Mock of Quickshell.Io.StdioCollector: collects a stream. With waitForEnd (the default) `text`
// is set once the stream closes; otherwise it grows as data arrives.
QtObject {
  id: root
  readonly property string text: __fmVisible
  readonly property var data: FmBytes.bytes(__fmVisible)
  property bool waitForEnd: true
  signal read(string data)
  signal streamFinished()

  property string __fmBuffer: ""
  property string __fmVisible: ""
  function __fmFeed(chunk) {
    __fmBuffer += String(chunk)
    if (!waitForEnd) __fmVisible = __fmBuffer
    read(String(chunk))
  }
  function __fmEnd() {
    __fmVisible = __fmBuffer
    streamFinished()
    __fmBuffer = ""
  }
}
