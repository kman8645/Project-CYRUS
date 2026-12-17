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

  // A self-change being drafted: CYRUS refreshes data/drafting.json every few seconds while it works.
  property double draftStarted: 0
  property string draftRequest: ""
  property bool draftReady: false   // the review terminal is open
  property bool wasDrafting: false
  property double judgeAt: 0        // when to decide a vanished draft failed
  property double failedUntil: 0
  property double now: Date.now()
  property bool blink: false
  readonly property bool drafting: draftStarted > 0
  readonly property string draftText: {
    if (drafting) {
      var s = Math.max(0, Math.floor(now / 1000 - draftStarted))
      return strings.t("drafting") + " " + Math.floor(s / 60) + "m " + (s % 60) + "s"
    }
    return draftReady ? strings.t("draftReady") : (now < failedUntil ? strings.t("draftFailed") : "")
  }
  readonly property string draftMark: drafting ? (blink ? "●" : "○") : (draftReady ? "✔" : "✖")

  Process {
    id: draft
    command: ["sh", "-c", "d=\"${CYRUS_DATA:-$HOME/Projects/cyrus/data}\"; cat \"$d/drafting.json\" 2>/dev/null || echo '{}'; [ -f \"$d/draft-ready\" ] && echo ready || echo none"]
    stdout: StdioCollector {
      onStreamFinished: {
        var lines = text.split("\n")
        var info = {}
        try { info = JSON.parse(lines[0]) } catch (e) {}
        root.now = Date.now()
        var live = info.started > 0 && info.heartbeat > 0 && root.now / 1000 - info.heartbeat < 15
        root.draftReady = lines[1] === "ready"
        root.draftStarted = live ? info.started : 0
        root.draftRequest = live ? String(info.request || "") : ""
        if (live) {
          root.wasDrafting = true
          root.judgeAt = 0
        } else if (root.wasDrafting) {
          root.wasDrafting = false
          root.judgeAt = root.now + 3000  // give the review terminal a moment to appear
        }
        if (root.draftReady) {
          root.judgeAt = 0
        } else if (root.judgeAt > 0 && root.now >= root.judgeAt) {
          root.judgeAt = 0
          root.failedUntil = root.now + 10000
        }
      }
    }
  }

  // Always polls, so the bar shows a draft even when the panel is closed.
  Timer {
    interval: 1000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: draft.running = true
  }

  Timer {
    interval: 600
    running: root.drafting
    repeat: true
    onTriggered: root.blink = !root.blink
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰚩" + (root.draftText ? " " + root.draftMark + " " + root.draftText : "")
    active: panel.visible || root.drafting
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
          visible: root.draftText !== ""
          spacing: 8
          Rectangle {
            width: 10
            height: 10
            radius: 5
            anchors.verticalCenter: parent.verticalCenter
            color: root.drafting ? "#89b4fa" : (root.draftReady ? "#a6e3a1" : "#f38ba8")
            SequentialAnimation on opacity {
              running: root.drafting
              loops: Animation.Infinite
              NumberAnimation { to: 0.25; duration: 600 }
              NumberAnimation { to: 1; duration: 600 }
            }
          }
          Label { text: root.draftText; font.bold: true }
        }
        Label {
          width: parent.width
          visible: root.drafting && root.draftRequest !== ""
          text: root.draftRequest
          color: "#a6adc8"
        }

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
