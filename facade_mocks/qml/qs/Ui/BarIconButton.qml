import QtQuick
import Quickshell
import qs.Commons

// Mock of qs.Ui.BarIconButton: a WidgetButton sized as a square icon slot. The optical-centring
// glyph measurements of the real one are reported as 0 (nothing is painted headless).
WidgetButton {
  id: root
  property Component iconComponent: null
  property real slotSize: Style.bar.iconSlot
  property real opticalSize: Style.bar.iconCanvas
  property bool debugOpticalBounds: Quickshell.env("OMARCHY_DEBUG_BAR_ICONS") === "1"
  readonly property real opticalCenterErrorX: 0
  readonly property real glyphPaintedWidth: 0
  readonly property real glyphBaselineY: 0
  readonly property int glyphFontSize: iconComponent === null && text !== "" ? Math.round(fontSize) : 0

  labelVisible: false
  hasVisualContent: text !== "" || iconComponent !== null
  fontSize: Style.bar.iconFont
  fixedWidth: vertical ? -1 : slotSize
  fixedHeight: vertical ? slotSize : -1
}
