import QtQuick

// Mock of the shell's PluginBarStateApi (`bar.shell.bar`): scalar view of the active bar.
QtObject {
  required property string ownerPluginId
  property bool barHidden: false
  property int barSize: 0
  property string fontFamily: ""
  property string position: "top"
}
