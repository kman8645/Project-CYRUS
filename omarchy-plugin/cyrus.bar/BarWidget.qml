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

  property int updates: 0  // written by CYRUS when origin or public has something new

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: pending
    command: ["sh", "-c", "cat \"${CYRUS_DATA:-$HOME/Projects/cyrus/data}/update-pending\" 2>/dev/null || echo 0"]
    stdout: StdioCollector {
      onStreamFinished: root.updates = Math.max(0, parseInt(text.trim()) || 0)
    }
  }

  Timer {
    interval: 60000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: pending.running = true
  }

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
    text: root.icons[root.mode] + (root.updates > 0 ? " ●" : "")
    active: root.mode === "conversing" || root.mode === "thinking" || root.mode === "speaking"
    tooltipText: strings.t(root.mode) + (root.updates > 0 ? " " + strings.t("updates") : "")
    onPressed: function(mouseButton) {
      root.bar.run(root.mode === "off" ? "systemctl --user start cyrus" : "systemctl --user stop cyrus")
    }
  }
}
