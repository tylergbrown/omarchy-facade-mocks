import QtQuick
import Quickshell
import qs.Commons
import qs.Ui
import FacadeMocksHost

// The mock bar slot: loads one widget, builds the facades it would get from Omarchy 4.0.4
// (PluginBarApi as `bar`, PluginShellApi as `bar.shell`, PluginBarStateApi as `bar.shell.bar`)
// and injects bar / moduleName / settings the way the real bar does: only for properties the
// widget declares, after the widget has completed (Qt.callLater), and again when settings change.
Item {
  id: slot
  property string pluginId: ""
  property string moduleName: pluginId
  property url source
  property var entry: ({ id: pluginId })          // the shell.json layout entry for this widget
  property var barValues: ({})                      // colours / geometry recorded from the real bar
  property var layout: ({ left: [], center: [], right: [] })
  property var openPanels: ({})

  readonly property var moduleSettings: __fmEntrySettings(entry)
  readonly property Item activeItem: loader.item
  property var clickTargets: []

  function __fmEntrySettings(e) {
    var copy = {}
    if (e === null || typeof e !== "object" || Array.isArray(e)) return copy
    for (var k in e) if (k !== "id") copy[k] = e[k]
    return copy
  }

  width: activeItem ? Math.max(1, activeItem.implicitWidth) : 1
  height: activeItem ? Math.max(1, activeItem.implicitHeight) : 1

  Loader {
    id: loader
    source: slot.source
    onStatusChanged: if (status === Loader.Error) Host.loadError(String(slot.source))
  }

  PluginBarStateApi {
    id: barState
    ownerPluginId: slot.pluginId
    barHidden: false
    barSize: slot.barValues.barSize !== undefined ? slot.barValues.barSize : 26
    fontFamily: slot.barValues.fontFamily !== undefined ? slot.barValues.fontFamily : "monospace"
    position: slot.barValues.position !== undefined ? slot.barValues.position : "top"
  }

  PluginShellApi {
    id: shellApi
    pluginId: slot.pluginId
    bar: barState
    barConfig: ({ centerAnchor: "omarchy.clock", layout: Util.cloneJson(slot.layout), position: barState.position, transparent: false })
    idleConfig: ({})
    _serviceLookup: function(id) { Host.record("shell.serviceFor", [id]); return null }
    _firstPartyServiceLookup: function(id) { Host.record("shell.firstPartyServiceFor", [id]); return null }
    _barEntryShellLookup: function(ownerId, name) { Host.record("shell.pluginShellForBarEntry", [ownerId, name]); return null }
    _summon: function(id, payload) { return Host.shellCall("summon", id, payload, slot.pluginId) }
    _hide: function(id) { return Host.shellCall("hide", id, "", slot.pluginId) }
    _toggle: function(id, payload) { return Host.shellCall("toggle", id, payload, slot.pluginId) }
    _isOpen: function(id) { return Host.shellCall("isPluginOpen", id, "", slot.pluginId) }
    _updateSettings: function(id, settings) {
      Host.record("shell.updateEntryInline", [id, settings])
      if (id !== slot.pluginId && id !== slot.moduleName) return false
      var next = { id: slot.moduleName }
      for (var k in settings) if (k !== "id") next[k] = settings[k]
      if (JSON.stringify(next) === JSON.stringify(slot.entry)) return false
      slot.entry = next
      return true
    }
    _mutateBarConfig: function(mutator) { Host.record("shell.mutateShellConfig", []); return false }
  }

  PluginBarApi {
    id: barApi
    pluginId: slot.pluginId
    moduleName: slot.moduleName
    shell: shellApi
    foreground: slot.barValues.foreground || "#a9b1d6"
    barForeground: slot.barValues.barForeground || "#a9b1d6"
    background: slot.barValues.background || "#1a1b26"
    urgent: slot.barValues.urgent || "#f7768e"
    fontFamily: barState.fontFamily
    position: barState.position
    vertical: barState.position === "left" || barState.position === "right"
    barSize: barState.barSize
    transparent: false
    layoutConfig: Util.cloneJson(slot.layout)
    clickTargets: slot.clickTargets
    _showTooltip: function(target, text) { Host.tooltip(true, text) }
    _hideTooltip: function(target) { Host.tooltip(false, "") }
    _registerClickTarget: function(target) {
      if (slot.clickTargets.indexOf(target) === -1) { var n = slot.clickTargets.slice(); n.push(target); slot.clickTargets = n }
    }
    _unregisterClickTarget: function(target) {
      var i = slot.clickTargets.indexOf(target)
      if (i !== -1) { var n = slot.clickTargets.slice(); n.splice(i, 1); slot.clickTargets = n }
    }
    _requestPopout: function(owner) { Host.record("bar.requestPopout", []); barApi.activePopout = owner }
    _releasePopout: function(owner) { Host.record("bar.releasePopout", []); if (barApi.activePopout === owner) barApi.activePopout = null }
    _switchPanelFrom: function(owner, direction) { Host.record("bar.switchPanelFrom", [direction]); return false }
    _targetBelongsToWindow: function(target, window) { return false }
    _moduleWidgets: function(id) { return id === slot.moduleName && slot.activeItem ? [slot.activeItem] : [] }
    _run: function(command) { Host.record("bar.run", [command]); Util.execDetached(command) }
    _setCenterHoverRevealSuppressed: function(v) { barApi._centerHoverRevealSuppressed = v }
  }

  function injectProps() {
    var target = activeItem
    if (!target) return
    if ("bar" in target) target.bar = barApi
    if ("moduleName" in target) target.moduleName = moduleName
    if ("settings" in target) target.settings = moduleSettings
  }
  onActiveItemChanged: Qt.callLater(injectProps)
  onModuleSettingsChanged: injectProps()

  // the bar's click routing (Bar.moduleTargetClickable / moduleClickTargetAt), minus geometry:
  // the last registered clickable target wins, else the widget itself if clickable
  function __fmClickable(t) {
    return !!t && t.visible !== false && t.opacity !== 0 && t.interactive !== false
      && t.pressable !== false && t.concealed !== true && typeof t.triggerPress === "function"
  }
  function __fmClick(button) {
    for (var i = clickTargets.length - 1; i >= 0; i--) {
      if (__fmClickable(clickTargets[i])) { clickTargets[i].triggerPress(button); return true }
    }
    if (__fmClickable(activeItem)) { activeItem.triggerPress(button); return true }
    return false
  }
  readonly property var __fmBar: barApi
  readonly property var __fmShell: shellApi
}
