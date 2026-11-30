"""Generate the Style, Color and Border mock singletons from a recorded facade snapshot.

The recorded values (fonts, sizes, spacing, palette) become plain writable properties, so a test
can override any of them. Methods that widgets plausibly call get small implementations with the
real semantics; everything else becomes a stub that warns once when called.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMONS = HERE / "qml" / "qs" / "Commons"

STYLE_METHODS = {
    "styleRawNum": "function styleRawNum(key) { var n = Number(styleOverrides[key]); return (styleOverrides[key] !== undefined && styleOverrides[key] !== null && styleOverrides[key] !== '' && isFinite(n)) ? n : null }",
    "styleNum": "function styleNum(key, fallback) { var n = styleRawNum(key); return n === null ? fallback : n }",
    "styleAlpha": "function styleAlpha(key, fallback) { return Util.clampAlpha(styleNum(key, fallback)) }",
    "styleString": "function styleString(key, fallback) { var v = styleOverrides[key]; if (typeof v !== 'string') return fallback; v = v.trim(); return v.length > 0 ? v : fallback }",
    "spaceReal": "function spaceReal(px) { var n = Number(px); return (!isFinite(n) || n <= 0) ? 0 : n * effectiveSpacingScale }",
    "space": "function space(px) { var n = spaceReal(px); return n <= 0 ? 0 : Math.max(1, Math.round(n)) }",
    "spacingToken": "function spacingToken(key, fallback) { var n = Number(spacingOverrides[key]); return (spacingOverrides[key] !== undefined && isFinite(n) && n >= 0) ? Math.round(n) : space(fallback) }",
    "fontPx": "function fontPx(mult) { return Math.max(1, Math.round(fontBaseSize * mult)) }",
    "fontToken": "function fontToken(key, fallback) { var n = Number(fontOverrides[key]); return (isFinite(n) && n > 0) ? Math.round(n) : fallback }",
    "barToken": "function barToken(key, fallback) { var n = Number(barOverrides[key]); var base = (isFinite(n) && n > 0) ? n : fallback; if (barScaleWithFont) base *= fontScale; return Math.max(1, Math.round(base)) }",
    "boolToken": "function boolToken(value, fallback) { if (value === undefined || value === null) return fallback; var s = String(value).trim().toLowerCase(); if (['true','1','yes','on'].indexOf(s) !== -1) return true; if (['false','0','no','off'].indexOf(s) !== -1) return false; return fallback }",
    "colorFromHex": "function colorFromHex(value, fallback) { var s = String(value || '').trim(); return /^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$/.test(s) ? Qt.color(s.length === 4 ? '#' + s[1] + s[1] + s[2] + s[2] + s[3] + s[3] : s) : fallback }",
    "resolveStateColor": "function resolveStateColor(token, foreground, accent, urgent, fallback) { var t = String(token || '').trim().toLowerCase(); if (t === 'foreground' || t === 'text') return foreground; if (t === 'accent') return accent; if (t === 'urgent') return urgent; return colorFromHex(token, fallback) }",
    "normalStateColor": "function normalStateColor(f, a, u) { return resolveStateColor(normalColorToken, f, a, u, f) }",
    "hoverStateColor": "function hoverStateColor(f, a, u) { return resolveStateColor(hoverColorToken, f, a, u, f) }",
    "selectedStateColor": "function selectedStateColor(f, a, u) { return resolveStateColor(selectedColorToken, f, a, u, f) }",
    "pressedStateColor": "function pressedStateColor(f, a, u) { return resolveStateColor(pressedColorToken, f, a, u, hoverStateColor(f, a, u)) }",
    "focusStateColor": "function focusStateColor(f, a, u) { return resolveStateColor(focusColorToken, f, a, u, hoverStateColor(f, a, u)) }",
    "selectionStateColor": "function selectionStateColor(f, a, u) { return resolveStateColor(selectionColorToken, f, a, u, f) }",
    "normalFillFor": "function normalFillFor(f, a, u) { return Util.alpha(normalStateColor(f, a, u), normalFillAlpha) }",
    "hoverFillFor": "function hoverFillFor(f, a, u) { return Util.alpha(hoverStateColor(f, a, u), hoverFillAlpha) }",
    "selectedFillFor": "function selectedFillFor(f, a, u) { return Util.alpha(selectedStateColor(f, a, u), selectedFillAlpha) }",
    "pressedFillFor": "function pressedFillFor(f, a, u) { return Util.alpha(pressedStateColor(f, a, u), pressedFillAlpha) }",
    "focusFillFor": "function focusFillFor(f, a, u) { return Util.alpha(focusStateColor(f, a, u), focusFillAlpha) }",
    "selectionFillFor": "function selectionFillFor(f, a, u) { return Util.alpha(selectionStateColor(f, a, u), selectionFillAlpha) }",
    "normalBorderFor": "function normalBorderFor(f, a, u) { return Util.alpha(normalStateColor(f, a, u), normalBorderAlpha) }",
    "hoverBorderFor": "function hoverBorderFor(f, a, u) { return Util.alpha(hoverStateColor(f, a, u), hoverBorderAlpha) }",
    "selectedBorderFor": "function selectedBorderFor(f, a, u) { return Util.alpha(selectedStateColor(f, a, u), selectedBorderAlpha) }",
    "focusBorderFor": "function focusBorderFor(f, a, u) { return Util.alpha(focusStateColor(f, a, u), focusBorderAlpha) }",
    "controlFill": "function controlFill(focused, hot, f, a) { return focused ? focusFillFor(f, a, a) : (hot ? hoverFillFor(f, a, a) : normalFillFor(f, a, a)) }",
    "controlBorder": "function controlBorder(focused, hot, f, a) { return focused ? focusBorderFor(f, a, a) : (hot ? hoverBorderFor(f, a, a) : normalBorderFor(f, a, a)) }",
    "controlBorderWidth": "function controlBorderWidth(focused, hot) { return focused ? focusBorderWidth : (hot ? hoverBorderWidth : normalBorderWidth) }",
    "refresh": "function refresh() {}",
    "scheduleRefresh": "function scheduleRefresh() {}",
    "resolveFontFamily": "function resolveFontFamily() {}",
    "applyShellValues": "function applyShellValues(values) {}",
    "applyGapsOutJson": "function applyGapsOutJson(raw) {}",
    "applyRoundingJson": "function applyRoundingJson(raw) {}",
}

COLOR_METHODS = {
    "pick": "function pick(key, fallback) { var v = shellValues[key]; return (typeof v === 'string' && v.length > 0) ? v : fallback }",
    "pickAlpha": "function pickAlpha(key, fallback) { var v = shellValues[key]; if (typeof v !== 'string' || v.length === 0) return fallback; var n = Number(v); return isFinite(n) ? Util.clampAlpha(n) : fallback }",
    "firstColorToken": "function firstColorToken(value) { var parts = String(value || '').trim().split(/\\s+/); for (var i = 0; i < parts.length; i++) if (!/^-?\\d+(?:\\.\\d+)?deg$/.test(parts[i])) return parts[i]; return value }",
    "flatColor": "function flatColor(value, fallback) { var token = firstColorToken(value); var role = String(token || '').trim().toLowerCase(); if (role === 'foreground' || role === 'text') return foreground; if (role === 'accent') return accent; if (role === 'urgent') return urgent; if (role === 'muted') return muted; if (role === 'background') return background; return /^#[0-9A-Fa-f]{3,8}$/.test(String(token)) ? Qt.color(token) : fallback }",
    "composed": "function composed(colorKey, alphaKey, colorFallback, alphaFallback) { return Util.alpha(flatColor(pick(colorKey, colorFallback), colorFallback), pickAlpha(alphaKey, alphaFallback)) }",
    "loadColors": "function loadColors(raw) {}",
    "parseShell": "function parseShell(raw) { return ({}) }",
    "mergeShell": "function mergeShell() {}",
    "loadShell": "function loadShell(raw) {}",
    "loadUserShell": "function loadUserShell(raw) {}",
}

BORDER_METHODS = {
    "none": "function none() { return flat('transparent', 0) }",
    "flat": "function flat(color, width) { var w = Number(width) || 0; return { color: color || 'transparent', widths: { top: w, right: w, bottom: w, left: w }, gradient: { colors: [], angle: 0, enabled: false } } }",
    "isNone": "function isNone(spec) { return !spec || !spec.widths || (spec.widths.top + spec.widths.right + spec.widths.bottom + spec.widths.left) === 0 }",
    "uniformWidth": "function uniformWidth(spec) { return spec && spec.widths ? spec.widths.top : 0 }",
}


def qml_str(s):
    return json.dumps(s, ensure_ascii=False)


def is_qobject(desc):
    return desc.get("t") == "object" and "objectName" in desc.get("keys", [])


def kind_of(desc):
    keys = set(desc.get("keys", []))
    if {"command", "stdout", "running"} <= keys:
        return "Process"
    if {"watchChanges", "path", "setText"} <= keys:
        return "FileView"
    if {"interval", "triggered", "repeat"} <= keys:
        return "Timer"
    return None


def map_value(desc):
    """Rebuild a plain JSON value from a recorded description (as far as it was recorded)."""
    t = desc.get("t")
    if t in ("number", "string", "boolean"):
        return desc.get("v")
    if t == "null":
        return None
    if t == "array":
        return []
    if t == "object":
        return {k: map_value(v) for k, v in desc.get("m", {}).items()} if "m" in desc else {}
    if t == "color":
        return desc.get("v")
    return None


def emit_members(members, methods, owner, indent, out, warned_name):
    pad = " " * indent
    names = sorted(members)
    for k in names:
        d = members[k]
        t = d.get("t")
        if k == "objectName":
            continue
        if t in ("signal", "function"):
            if k.endswith("Changed") and k[:-7] in members:
                continue
            if k in methods:
                out.append(pad + methods[k])
            else:
                out.append(pad + f"function {k}() {{ Host.stub({qml_str(owner + '.' + k)}); return undefined }}")
            continue
        if t == "number":
            v = d.get("v")
            out.append(pad + f"property real {k}: {json.dumps(v) if isinstance(v, (int, float)) else 0}")
        elif t == "string":
            out.append(pad + f"property string {k}: {qml_str(d.get('v', ''))}")
        elif t == "boolean":
            out.append(pad + f"property bool {k}: {'true' if d.get('v') else 'false'}")
        elif t == "color":
            out.append(pad + f"property color {k}: {qml_str(d.get('v', '#000000'))}")
        elif t == "font":
            f = d.get("v", {})
            spec = {"family": f.get("family", "monospace"), "pixelSize": f.get("pixelSize", 12)}
            if f.get("bold"):
                spec["bold"] = True
            if isinstance(f.get("weight"), (int, float)):
                spec["weight"] = f["weight"]
            out.append(pad + f"property font {k}: Qt.font({json.dumps(spec)})")
        elif t in ("null", "undefined"):
            out.append(pad + f"property var {k}: null")
        elif t == "array":
            out.append(pad + f"property var {k}: []")
        elif t == "object":
            if is_qobject(d):
                kind = kind_of(d)
                if kind == "Process":
                    m = d.get("m", {})
                    parsers = [f"{s}: StdioCollector {{}}" for s in ("stdout", "stderr")
                               if m.get(s, {}).get("t") == "object"]
                    out.append(pad + f"property QtObject {k}: Process {{ {'; '.join(parsers)} }}")
                elif kind:
                    out.append(pad + f"property QtObject {k}: {kind} {{}}")
                elif "m" in d:
                    out.append(pad + f"property QtObject {k}: QtObject {{")
                    emit_members(d["m"], {}, owner + "." + k, indent + 2, out, warned_name)
                    out.append(pad + "}")
                else:
                    out.append(pad + f"property QtObject {k}: QtObject {{}}")
            else:
                out.append(pad + f"property var {k}: ({json.dumps(map_value(d), ensure_ascii=False, sort_keys=True)})")
        else:
            out.append(pad + f"property var {k}: null")


def generate(snapshot_path, out_dir=COMMONS):
    snap = json.loads(Path(snapshot_path).read_text())
    shapes = snap["shapes"]
    rec = snap.get("recordedOn", {})
    header = ("// GENERATED by facade_mocks/gen_commons.py from {src} (Omarchy {ver}). Do not edit by hand:\n"
              "// run `fmock regen` instead. Values are the recorded theme's; tests can override any property.\n")
    jobs = [("Style", "Style", STYLE_METHODS), ("Color", "Commons.Color", COLOR_METHODS), ("Border", "Border", BORDER_METHODS)]
    for name, key, methods in jobs:
        members = shapes[key]["m"]
        lines = ["pragma Singleton", "import QtQuick", "import Quickshell", "import Quickshell.Io", "import FacadeMocksHost", "",
                 header.format(src=Path(snapshot_path).name, ver=rec.get("omarchy", "?")).rstrip("\n"),
                 "QtObject {", "  id: root"]
        emit_members(members, methods, name, 2, lines, name)
        lines.append("}")
        (Path(out_dir) / f"{name}.qml").write_text("\n".join(lines) + "\n")
    return [f"{n}.qml" for n, _, _ in jobs]


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else str(HERE.parent / "snapshots" / "omarchy-4.0.4.json")
    print("wrote", generate(src))
