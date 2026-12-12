import QtQuick

Rectangle {
  id: root

  required property Theme theme
  property string text: ""
  property bool primary: false
  property bool warn: false  // drawn in the warning colour
  signal clicked()

  implicitWidth: label.implicitWidth + 28
  implicitHeight: label.implicitHeight + 14
  radius: theme.radius
  color: warn ? theme.red : (primary ? theme.accent : (mouse.containsMouse ? theme.selection : theme.raised))
  border.width: 1
  border.color: mouse.containsMouse ? theme.foreground : (primary || warn ? "transparent" : Qt.alpha(theme.dim, 0.5))
  opacity: enabled ? 1 : 0.5

  Text {
    id: label
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: root.text
    color: root.warn ? "#101010" : (root.primary ? root.theme.accentText : root.theme.foreground)
    font.family: "monospace"
    font.pixelSize: root.theme.textSize
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.clicked()
  }
}
