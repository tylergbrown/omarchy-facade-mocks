"""Static checks for pitfalls found while recording Omarchy 4.0.4's real facades."""
from __future__ import annotations

import json
import re
from pathlib import Path

MOCKED_UI = {"WidgetButton", "BarIconButton", "BarIndicator", "BarWidget", "PluginBarApi"}
REAL_UI = {"BarIndicator", "BarIconButton", "BarWidget", "BorderOverlay", "BorderSurface", "Button", "ButtonGroup",
           "ConfirmDialog", "CursorSurface", "Dropdown", "KeyboardPanel", "MultiSelect", "NumberField", "OpticalGlyph",
           "Panel", "PanelActionButton", "PanelController", "PanelKeyCatcher", "PanelHero", "PanelSectionHeader",
           "PanelSeparator", "PanelSlider", "PanelToolTip", "PluginBarApi", "PointerMoveGate", "ScreenMoveRemap",
           "PopupCard", "SearchableDropdown", "SpeedTestOverlay", "TextField", "Toggle", "ToggleSwitch", "WidgetButton"}


def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    return "\n".join(re.sub(r"(^|[^:])//.*$", r"\1", line) for line in src.split("\n"))


def _block_after(src: str, start: int) -> str:
    rest = src[start:].lstrip(" \t")
    if not rest.startswith("{"):                      # one-line handler: `Component.onCompleted: foo()`
        end = src.find("\n", start)
        return src[start:] if end == -1 else src[start:end]
    i = src.find("{", start)
    depth = 0
    for j in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    return src[i:]


def lint(plugin_dir) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    d = Path(plugin_dir)
    mf = d / "manifest.json"
    if not mf.is_file():
        return [("error", "manifest.json not found")]
    try:
        m = json.loads(mf.read_text())
    except ValueError as e:
        return [("error", f"manifest.json is not valid JSON: {e}")]
    for k in ("schemaVersion", "id", "name", "version", "kinds", "entryPoints"):
        if k not in m:
            out.append(("error", f"manifest: missing {k!r}"))
    if "bar-widget" in (m.get("kinds") or []):
        ep = (m.get("entryPoints") or {}).get("barWidget")
        if not ep:
            out.append(("error", "manifest: kind bar-widget but no entryPoints.barWidget"))
        elif not (d / ep).is_file():
            out.append(("error", f"manifest: entry point {ep} does not exist"))
        if (m.get("barWidget") or {}).get("defaults"):
            out.append(("info", "manifest barWidget.defaults are only shown by the settings panel; Omarchy 4.0.4 does "
                                "not merge them into `settings` (enable writes just {\"id\"}), so keep a fallback for every key"))
    for q in sorted(d.rglob("*.qml")):
        rel = q.relative_to(d)
        raw = q.read_text(errors="replace")
        src = _strip_comments(raw)
        lines = src.split("\n")
        for n, line in enumerate(lines, 1):
            if re.search(r"(?<![\w.])Color\.(foreground|background|accent|urgent|muted|bar|popups|tooltip|menu)\b", line):
                out.append(("error", f"{rel}:{n}: bare `Color.` resolves to Qt's Color helpers on 4.0.4 (value undefined); "
                                     "add `import qs.Commons as Commons` and use `Commons.Color.`"))
            if re.search(r"\bon(Stdout|Stderr|ClearEnvironment)Changed\s*:", line):
                out.append(("error", f"{rel}:{n}: Quickshell's Process has no such signal (its notify signals are "
                                     "stdoutParserChanged / stderrParserChanged / environmentClearChanged)"))
            for t in re.findall(r"^\s*([A-Z]\w+)\s*\{", line):
                if t in REAL_UI and t not in MOCKED_UI and re.search(r"^import qs\.Ui\s*$", src, re.M):
                    out.append(("info", f"{rel}:{n}: qs.Ui.{t} is not mocked by Facade Mocks yet; this file will not load under fmock"))
        for mo in re.finditer(r"Component\.onCompleted\s*:", src):
            body = _block_after(src, mo.end())
            if re.search(r"(?<![\w.])bar\s*\.", body) or re.search(r"(?<![\w.])settings\s*[.\[]", body):
                n = src[: mo.start()].count("\n") + 1
                out.append(("warning", f"{rel}:{n}: Component.onCompleted reads bar/settings, but Omarchy 4.0.4 injects them "
                                       "after completion (bar is null, settings {} at that point); react in onBarChanged / "
                                       "onSettingsChanged or a binding instead"))
        for n, line in enumerate(lines, 1):
            if re.search(r"(?<![\w.])settings\s*(\.\w+|\[\s*[\"']\w+[\"']\s*\])", line) and not re.search(
                    r"settings\s*\?|settings\s*&&|=== *undefined|!== *undefined|\?\?|\|\||function setting", line):
                out.append(("warning", f"{rel}:{n}: settings read without a fallback; keys from the manifest's defaults are "
                                       "not there unless the user saved them (use a setting(name, fallback) helper)"))
        imports = re.findall(r"^import\s+(QtQuick|Quickshell)\s*$", src, re.M)
        if "Timer" in src and "QtQuick" in imports and "Quickshell" in imports and imports.index("Quickshell") < imports.index("QtQuick"):
            out.append(("info", f"{rel}: `import Quickshell` comes before `import QtQuick`, so Timer is QtQuick's and runs on the "
                                "real clock under fmock (h.advance() will not fire it); put QtQuick first"))
    return out
