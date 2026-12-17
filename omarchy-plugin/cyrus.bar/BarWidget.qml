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
    text: root.icons[root.mode] + (root.updates > 0 ? " ●" : "") + (root.draftText ? " " + root.draftMark + " " + root.draftText : "")
    active: root.mode === "conversing" || root.mode === "thinking" || root.mode === "speaking" || root.drafting
    tooltipText: (root.draftText ? root.draftText + (root.draftRequest ? ": " + root.draftRequest : "") + "\n" : "") + strings.t(root.mode) + (root.updates > 0 ? " " + strings.t("updates") : "")
    onPressed: function(mouseButton) {
      root.bar.run(root.mode === "off" ? "systemctl --user start cyrus" : "systemctl --user stop cyrus")
    }
  }
}
