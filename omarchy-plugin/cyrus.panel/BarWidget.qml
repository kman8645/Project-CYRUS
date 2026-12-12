import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "cyrus.panel"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property string mode: "off"
  property var settings_: null  // { humor, swearing, personality } once loaded
  property string result: ""
  readonly property var modes: ["off", "loading", "listening", "conversing", "thinking", "speaking"]
  // Runs cyrus/panel.py. Arguments are passed separately, never pasted into the script.
  readonly property var panelCommand: ["sh", "-c", "cd \"$HOME/Projects/cyrus\" && exec .venv/bin/python -m cyrus.panel \"$@\"", "panel"]

  function change(args) {
    if (settingsProcess.running) return
    settingsProcess.command = panelCommand.concat(args)
    settingsProcess.running = true
  }

  function runTool(name) {
    runForResult(["tool", name])
  }

  // Runs a command whose reply is shown at the bottom of the panel.
  function runForResult(args) {
    if (toolProcess.running) return
    root.result = strings.t("working")
    toolProcess.command = panelCommand.concat(args)
    toolProcess.running = true
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: check
    command: ["sh", "-c", "systemctl --user is-active --quiet cyrus && cat \"$XDG_RUNTIME_DIR/cyrus-status\" || echo off"]
    stdout: StdioCollector {
      onStreamFinished: {
        var value = text.trim()
        root.mode = root.modes.indexOf(value) >= 0 ? value : "off"
      }
    }
  }

  // Only polls while the panel is open.
  Timer {
    interval: 1000
    running: panel.visible
    repeat: true
    triggeredOnStart: true
    onTriggered: check.running = true
  }

  Process {
    id: settingsProcess
    stdout: StdioCollector {
      onStreamFinished: {
        try {
          root.settings_ = JSON.parse(text)
        } catch (e) {
          root.result = strings.t("error")
        }
      }
    }
  }

  Process {
    id: toolProcess
    stdout: StdioCollector {
      onStreamFinished: root.result = text.trim() || strings.t("error")
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰚩"
    active: panel.visible
    tooltipText: strings.t("tooltip")
    onPressed: function(mouseButton) {
      panel.visible = !panel.visible
      if (panel.visible) {
        root.result = ""
        root.change(["state"])
      }
    }
  }

  component Label: Text {
    color: "#cdd6f4"
    font.pixelSize: 13
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
  }

  component Choice: Rectangle {
    id: choice
    property string label
    property bool selected: false
    signal picked()
    width: choiceText.implicitWidth + 18
    height: 28
    radius: 6
    color: selected ? "#89b4fa" : area.containsMouse ? "#45475a" : "#313244"

    Label {
      id: choiceText
      anchors.centerIn: parent
      text: choice.label
      color: choice.selected ? "#1e1e2e" : "#cdd6f4"
    }

    MouseArea {
      id: area
      anchors.fill: parent
      hoverEnabled: true
      onClicked: choice.picked()
    }
  }

  PopupWindow {
    id: panel
    anchor.item: button
    anchor.edges: Edges.Bottom
    anchor.gravity: Edges.Bottom
    implicitWidth: 340
    implicitHeight: content.implicitHeight + 28
    color: "transparent"
    grabFocus: true  // clicking anywhere else closes it
    visible: false

    Rectangle {
      anchors.fill: parent
      color: "#1e1e2e"
      border.color: "#45475a"
      radius: 10

      Column {
        id: content
        x: 14
        y: 14
        width: parent.width - 28
        spacing: 10

        Label { text: "CYRUS"; font.bold: true; font.pixelSize: 16 }
        Label { width: parent.width; text: strings.t(root.mode) }

        Row {
          spacing: 6
          Choice {
            label: strings.t(root.mode === "off" ? "turnOn" : "turnOff")
            onPicked: root.bar.run(root.mode === "off" ? "systemctl --user start cyrus" : "systemctl --user stop cyrus")
          }
          Choice {
            label: strings.t("restart")
            onPicked: root.bar.run("systemctl --user restart cyrus")
          }
        }

        Label { text: strings.t("personality"); font.bold: true }
        Flow {
          width: parent.width
          spacing: 6
          Repeater {
            model: ["normal", "cheerful", "serious", "pirate", "butler"]
            Choice {
              required property string modelData
              label: strings.t(modelData)
              selected: root.settings_ !== null && root.settings_.personality === modelData
              onPicked: root.change(["personality", modelData])
            }
          }
        }
        Label {
          width: parent.width
          visible: root.settings_ !== null && root.settings_.personality === "custom"
          text: strings.t("custom")
        }

        Label { text: strings.t("humor"); font.bold: true }
        Row {
          spacing: 6
          Repeater {
            model: [0, 25, 50, 75, 100]
            Choice {
              required property int modelData
              label: modelData + "%"
              selected: root.settings_ !== null && root.settings_.humor === modelData
              onPicked: root.change(["humor", String(modelData)])
            }
          }
        }

        Label { text: strings.t("swearing"); font.bold: true }
        Row {
          spacing: 6
          Choice {
            label: strings.t("on")
            selected: root.settings_ !== null && root.settings_.swearing
            onPicked: root.change(["swearing", "on"])
          }
          Choice {
            label: strings.t("offChoice")
            selected: root.settings_ !== null && !root.settings_.swearing
            onPicked: root.change(["swearing", "off"])
          }
        }

        Label { text: strings.t("tools"); font.bold: true }
        Flow {
          width: parent.width
          spacing: 6
          Repeater {
            model: ["briefing", "weather", "battery", "reminders"]
            Choice {
              required property string modelData
              label: strings.t(modelData)
              onPicked: root.runTool(modelData)
            }
          }
        }
        Label { text: strings.t("memory"); font.bold: true }
        Choice {
          label: strings.t("editMemory")
          onPicked: root.runForResult(["edit", "memory"])
        }

        // May quote calendars or reminders, so it's always shown as plain text.
        Label {
          width: parent.width
          visible: root.result !== ""
          text: root.result
        }
      }
    }
  }
}
