.pragma library
// Records the *shape* of a QML value: which members it has and what kind each one is
// (property type, function, signal, nested object). The same file runs inside the real
// Omarchy shell and under Facade Mocks, so the two recordings can be diffed.

function isQObject(v) {
  return v !== null && typeof v === "object" && typeof v.destroyed === "function"
    && v.objectName !== undefined
}

function isColor(v) {
  return v !== null && typeof v === "object" && typeof v.r === "number" && typeof v.hsvHue === "number"
}

function isFont(v) {
  return v !== null && typeof v === "object" && typeof v.pixelSize === "number" && typeof v.family === "string"
}

function scalar(v) {
  if (typeof v === "number" && !isFinite(v)) return String(v)
  return v
}

// depth: how many levels of nested QObjects to expand (0 = record the kind only)
function describe(v, depth) {
  if (v === null) return { t: "null" }
  if (v === undefined) return { t: "undefined" }
  var ty = typeof v
  if (ty === "function") {
    if (typeof v.connect === "function") return { t: "signal" }
    return { t: "function" }
  }
  if (ty !== "object") return { t: ty, v: scalar(v) }
  if (isColor(v)) return { t: "color", v: String(v) }
  if (isFont(v)) return { t: "font", v: { family: v.family, pixelSize: v.pixelSize, pointSize: v.pointSize, bold: v.bold, weight: v.weight } }
  if (Array.isArray(v)) return { t: "array", len: v.length }
  if (isQObject(v)) {
    var out = { t: "qobject", cls: String(v).replace(/\(0x[0-9a-f]+\)/, "").replace(/_QML_\d+/, "").replace(/\s.*$/, "") }
    if (depth > 0) out.m = members(v, depth - 1)
    return out
  }
  // plain JS object / variant map
  var keys = []
  try { for (var k in v) keys.push(k) } catch (e) {}
  keys.sort()
  var o = { t: "object", keys: keys }
  if (depth > 0) {
    o.m = {}
    for (var i = 0; i < keys.length; i++) {
      try { o.m[keys[i]] = describe(v[keys[i]], depth - 1) } catch (e2) { o.m[keys[i]] = { t: "error" } }
    }
  }
  return o
}

function members(obj, depth) {
  var out = {}
  var keys = []
  for (var k in obj) keys.push(k)
  keys.sort()
  for (var i = 0; i < keys.length; i++) {
    var name = keys[i]
    var val
    try { val = obj[name] } catch (e) { out[name] = { t: "error", v: String(e) }; continue }
    try { out[name] = describe(val, depth) } catch (e2) { out[name] = { t: "error", v: String(e2) } }
  }
  return out
}

// Run fn and record its result (or the exception) as JSON-safe data.
function call(fn) {
  try {
    var r = fn()
    if (r === undefined) return { ok: true, r: "<undefined>" }
    if (r !== null && typeof r === "object" && typeof r.r === "number") return { ok: true, r: String(r) }
    return { ok: true, r: JSON.parse(JSON.stringify(r)) }
  } catch (e) {
    return { ok: false, err: String(e) }
  }
}
