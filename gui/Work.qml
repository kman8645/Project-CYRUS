// One piece of CYRUS's work: some thinking, or a tool call and what came back.
import QtQuick

Column {
  id: root

  required property Theme theme
  property bool thinking: false
  property string title: ""
  property string body: ""     // the thinking, command or code
  property string output: ""
  property string status: ""   // "running", "ok", "error" or "stopped"
  property bool open: true     // not collapsed
  property bool full: false    // long text isn't cut short
  signal toggled()
  signal expanded()

  readonly property bool cuttable: tooLong(body) || tooLong(output)
  function tooLong(s) { return s.length > 600 || s.split("\n").length > 8 }
  function shorten(s, whole) {
    if (whole || !tooLong(s)) return s
    return s.split("\n").slice(0, 8).join("\n").slice(0, 600) + "\n…"
  }

  spacing: 4
  opacity: 0.85

  Text {
    width: root.width
    textFormat: Text.PlainText
    text: (root.open ? "▾ " : "▸ ") + root.title
      + (root.status === "running" ? " …" : (root.status === "error" ? "  (failed)" : (root.status === "stopped" ? "  (stopped)" : "")))
    wrapMode: Text.WrapAnywhere
    color: root.status === "error" ? root.theme.red : root.theme.dim
    font.family: "monospace"
    font.pixelSize: root.theme.textSize - 2

    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: root.toggled()
    }
  }

  TextEdit {
    visible: root.open && root.body !== ""
    x: 16
    width: root.width - 16
    textFormat: TextEdit.PlainText
    text: root.shorten(root.body, root.full)
    wrapMode: TextEdit.Wrap
    readOnly: true
    selectByMouse: true
    selectionColor: root.theme.selection
    selectedTextColor: root.theme.foreground
    color: root.theme.dim
    font.family: "monospace"
    font.pixelSize: root.theme.textSize - 2
    font.italic: root.thinking
    font.preferShaping: false
  }

  Rectangle {
    visible: root.open && root.output !== ""
    x: 16
    width: root.width - 16
    height: result.implicitHeight + 12
    radius: root.theme.radius
    color: root.theme.raised

    TextEdit {
      id: result
      x: 8
      y: 6
      width: parent.width - 16
      textFormat: TextEdit.PlainText
      text: root.shorten(root.output, root.full)
      wrapMode: TextEdit.WrapAnywhere
      readOnly: true
      selectByMouse: true
      selectionColor: root.theme.selection
      selectedTextColor: root.theme.foreground
      color: root.status === "error" ? root.theme.red : root.theme.dim
      font.family: "monospace"
      font.pixelSize: root.theme.textSize - 3
      font.preferShaping: false
    }
  }

  Text {
    visible: root.open && root.cuttable
    x: 16
    text: root.full ? "Show less" : "Show all"
    color: root.theme.accent
    font.family: "monospace"
    font.pixelSize: root.theme.textSize - 2

    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: root.expanded()
    }
  }
}
