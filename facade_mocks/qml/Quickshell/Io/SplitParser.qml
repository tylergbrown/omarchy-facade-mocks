import QtQuick

// Mock of Quickshell.Io.SplitParser: emits read(segment) for each splitMarker-separated piece;
// a trailing piece without a marker is emitted when the stream closes (as the real one does).
QtObject {
  id: root
  property string splitMarker: "\n"
  signal read(string data)

  property string __fmBuffer: ""
  function __fmFeed(chunk) {
    __fmBuffer += String(chunk)
    var m = splitMarker === "" ? "\n" : splitMarker
    var i
    while ((i = __fmBuffer.indexOf(m)) !== -1) {
      var seg = __fmBuffer.slice(0, i)
      __fmBuffer = __fmBuffer.slice(i + m.length)
      read(seg)
    }
  }
  function __fmEnd() {
    if (__fmBuffer !== "") { var rest = __fmBuffer; __fmBuffer = ""; read(rest) }
  }
}
