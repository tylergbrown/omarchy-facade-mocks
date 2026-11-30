pragma Singleton
import QtQuick
import Quickshell

// Mock of qs.Commons.Util (Omarchy 4.0.4). Pure helpers, reimplemented to give the same results
// as the real ones on the recorded cases (see snapshots/omarchy-4.0.4.json "behaviour").
// execDetached / execArgv go through the mock Quickshell.execDetached, so tests can see them.
QtObject {
  function clamp(value, min, max) {
    var n = Number(value)
    return isFinite(n) ? Math.min(max, Math.max(min, n)) : min
  }
  function clampAlpha(value) { return clamp(value, 0, 1) }
  function wheelSteps(accumulator, delta) {
    var d = Math.min(120, Math.max(-120, delta))
    var acc = accumulator * d < 0 ? 0 : accumulator
    var total = acc + d
    var steps = total < 0 ? Math.ceil(total / 120) : Math.floor(total / 120)
    return { steps: steps, remainder: total - steps * 120 }
  }
  function alpha(c, opacity) {
    var a = clampAlpha(opacity)
    if (!c) return Qt.rgba(0, 0, 0, a)
    var col = typeof c === "string" ? Qt.color(c) : c
    return Qt.rgba(col.r, col.g, col.b, a)
  }
  function fileUrl(path) {
    if (!path) return ""
    var parts = String(path).split("/")
    for (var i = 0; i < parts.length; i++) parts[i] = encodeURIComponent(parts[i])
    return "file://" + parts.join("/")
  }
  function shellQuote(value) {
    return "'" + String(value || "").split("'").join("'\\''") + "'"
  }
  function execDetached(command) { Quickshell.execDetached(["bash", "-lc", command]) }
  function execArgv(argv) { Quickshell.execDetached(["bash", "-lc", 'exec "$@"', "bash"].concat(argv)) }
  function isPlainObject(value) { return value !== null && typeof value === "object" && !Array.isArray(value) }
  function canonicalWidgetId(id) { return String(id || "") }
  function decodeBase64(value) {
    var s = String(value || "")
    if (s === "") return ""
    try { return Qt.atob(s) } catch (e) { return "" }
  }
  function cloneJson(value) { return JSON.parse(JSON.stringify(value === undefined ? null : value)) }
  function parseModuleJson(raw) {
    var text = String(raw || "").trim()
    if (text === "") return {}
    var lines = text.split("\n")
    try { return JSON.parse(lines[lines.length - 1]) } catch (e) { return { text: text } }
  }
  function editsFilter(event, text) {
    if (!text) return false
    if (event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) return false
    if (event.key === Qt.Key_U) return event.modifiers === Qt.ControlModifier
    return event.key === Qt.Key_Backspace
  }
  function editedFilter(event, text) {
    if (event.key === Qt.Key_U) return ""
    if (event.modifiers & Qt.ControlModifier) return text.replace(/\s+$/, "").replace(/\S+$/, "")
    return text.slice(0, -1)
  }
  function normalizeLayoutEntry(entry) {
    if (typeof entry === "string") return { id: canonicalWidgetId(entry) }
    if (!isPlainObject(entry) || !entry.id) return null
    var copy = cloneJson(entry)
    copy.id = canonicalWidgetId(copy.id)
    return copy
  }
  function normalizeLayoutSection(list) {
    var out = []
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length; i++) {
      var e = normalizeLayoutEntry(list[i])
      if (e) out.push(e)
    }
    return out
  }
  function normalizeLayout(layout) {
    var src = isPlainObject(layout) ? layout : {}
    return { left: normalizeLayoutSection(src.left), center: normalizeLayoutSection(src.center), right: normalizeLayoutSection(src.right) }
  }
}
