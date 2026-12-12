import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "cyrus.bar"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property string mode: "off"
  readonly property var icons: ({ off: "󰍭", loading: "󰔟", listening: "󰍬", conversing: "󰍬", thinking: "󰇘", speaking: "󰕾" })

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: check
    command: ["sh", "-c", "systemctl --user is-active --quiet cyrus && cat \"$XDG_RUNTIME_DIR/cyrus-status\" || echo off"]
    stdout: StdioCollector {
      onStreamFinished: {
        var value = text.trim()
        root.mode = root.icons.hasOwnProperty(value) ? value : "off"
      }
    }
  }

  Timer {
    interval: 1000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: check.running = true
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.icons[root.mode]
    active: root.mode === "conversing" || root.mode === "thinking" || root.mode === "speaking"
    tooltipText: strings.t(root.mode)
    onPressed: function(mouseButton) {
      root.bar.run(root.mode === "off" ? "systemctl --user start cyrus" : "systemctl --user stop cyrus")
    }
  }
}
