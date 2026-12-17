//@ pragma AppId org.omarchy.cyrus
// The CYRUS window. All the thinking happens in cyrus/gui.py; this only shows it.
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io

ShellRoot {
  FloatingWindow {
    id: window
    title: "CYRUS"
    implicitWidth: 760
    implicitHeight: 760
    color: skin.background
    onVisibleChanged: if (!visible) Qt.quit()

    readonly property string root: Quickshell.env("CYRUS_ROOT")
    property bool busy: false
    property bool streaming: false  // the last message is still being written
    property var asks: []           // things waiting for your yes or no, oldest first
    readonly property var ask: asks.length ? asks[0] : null
    property double askShownAt: 0
    onAskChanged: askShownAt = Date.now()

    property bool auto: false       // Automatic mode; always starts off
    property bool showWork: true   // thinking and tool calls
    property int thought: -1        // the row of the thinking being written

    function add(who, body, title, key) {
      messages.append({ who: who, body: body, title: title || "", key: key || "", output: "",
                        status: who === "tool" ? "running" : "", open: true, full: false })
      streaming = false
      Qt.callLater(list.positionViewAtEnd)
    }

    // Nothing is still running once the reply is over.
    function settle() {
      for (let i = 0; i < messages.count; i++)
        if (messages.get(i).status === "running") messages.setProperty(i, "status", "stopped")
    }

    function tell(message) { bridge.write(JSON.stringify(message) + "\n") }

    function send() {
      var text = input.text.trim()
      if (!text || busy) return
      add("you", text)
      input.text = ""
      busy = true
      tell({ type: "send", text: text })
    }

    function answer(allow) {
      if (!ask) return
      // A key already on its way when the question appeared shouldn't approve it.
      if (allow && Date.now() - askShownAt < 500) return
      var id = ask.id
      if (!allow) add("note", "Denied: " + ask.title)
      asks = asks.slice(1)
      tell({ type: "answer", id: id, allow: allow })
    }

    function toggleAuto() {
      auto = !auto
      tell({ type: "mode", auto: auto })
    }

    function stop() { if (busy) tell({ type: "stop" }) }

    function newChat() {
      tell({ type: "new" })
      messages.clear()
      asks = []
      busy = false
      streaming = false
    }

    function receive(line) {
      var m
      try { m = JSON.parse(line) } catch (e) { return }
      if (m.type === "start") {
        streaming = false
      } else if (m.type === "text") {
        if (!streaming) {
          add("cyrus", "")
          streaming = true
        }
        const last = messages.count - 1
        messages.setProperty(last, "body", messages.get(last).body + m.text)
        Qt.callLater(list.positionViewAtEnd)
      } else if (m.type === "thinking") {
        if (m.new || thought < 0 || thought >= messages.count) {
          add("thinking", m.text, "Thinking")
          thought = messages.count - 1
        } else {
          messages.setProperty(thought, "body", m.text)
          Qt.callLater(list.positionViewAtEnd)
        }
      } else if (m.type === "tool") {
        add("tool", m.detail, m.title, m.id)
      } else if (m.type === "result") {
        for (let i = messages.count - 1; i >= 0; i--) {
          if (messages.get(i).key !== m.id) continue
          messages.setProperty(i, "output", m.text)
          messages.setProperty(i, "status", m.error ? "error" : "ok")
          Qt.callLater(list.positionViewAtEnd)
          break
        }
      } else if (m.type === "ask") {
        asks = asks.concat([m])
      } else if (m.type === "cancel") {
        asks = asks.filter(function(a) { return a.id !== m.id })
      } else if (m.type === "error") {
        add("error", m.text)
        settle()
        busy = false
        asks = []
      } else if (m.type === "done") {
        settle()
        busy = false
        streaming = false
        asks = []
      }
    }

    // A self-change being drafted: CYRUS refreshes data/drafting.json every few seconds while it works.
    property double draftStarted: 0
    property bool draftReady: false   // the review terminal is open
    property bool wasDrafting: false
    property double judgeAt: 0        // when to decide a vanished draft failed
    property double failedUntil: 0
    property double now: Date.now()
    readonly property bool drafting: draftStarted > 0
    readonly property string draftText: {
      if (drafting) {
        var s = Math.max(0, Math.floor(now / 1000 - draftStarted))
        return "Drafting change… " + Math.floor(s / 60) + "m " + (s % 60) + "s"
      }
      return draftReady ? "Draft ready for review" : (now < failedUntil ? "Draft failed or stopped" : "")
    }

    Theme { id: skin }
    ListModel { id: messages }

    Process {
      id: draft
      command: ["sh", "-c", "d=\"${CYRUS_DATA:-" + window.root + "/data}\"; cat \"$d/drafting.json\" 2>/dev/null || echo '{}'; [ -f \"$d/draft-ready\" ] && echo ready || echo none"]
      stdout: StdioCollector {
        onStreamFinished: {
          var lines = text.split("\n")
          var info = {}
          try { info = JSON.parse(lines[0]) } catch (e) {}
          window.now = Date.now()
          var live = info.started > 0 && info.heartbeat > 0 && window.now / 1000 - info.heartbeat < 15
          window.draftReady = lines[1] === "ready"
          window.draftStarted = live ? info.started : 0
          if (live) {
            window.wasDrafting = true
            window.judgeAt = 0
          } else if (window.wasDrafting) {
            window.wasDrafting = false
            window.judgeAt = window.now + 3000  // give the review terminal a moment to appear
          }
          if (window.draftReady) {
            window.judgeAt = 0
          } else if (window.judgeAt > 0 && window.now >= window.judgeAt) {
            window.judgeAt = 0
            window.failedUntil = window.now + 10000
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

    Process {
      id: bridge
      running: true
      stdinEnabled: true
      workingDirectory: window.root
      command: [window.root + "/.venv/bin/python", "-u", "-m", "cyrus.gui"]
      stdout: SplitParser { onRead: data => window.receive(data) }
      onExited: window.add("error", "CYRUS's window lost its connection. Close it and open it again.")
    }

    Shortcut { sequences: ["Ctrl+Q", "Ctrl+W"]; onActivated: Qt.quit() }
    Shortcut { sequence: "Ctrl+N"; onActivated: window.newChat() }
    Shortcut { sequence: "Ctrl+T"; onActivated: window.showWork = !window.showWork }
    Shortcut { sequence: "Ctrl+M"; onActivated: window.toggleAuto() }
    Shortcut { sequence: "Escape"; onActivated: window.ask ? window.answer(false) : window.stop() }
    Shortcut { sequences: ["Ctrl+Return", "Ctrl+Enter"]; autoRepeat: false; onActivated: window.answer(true) }

    ColumnLayout {
      anchors.fill: parent
      anchors.margins: 16
      spacing: 12

      RowLayout {
        Layout.fillWidth: true
        spacing: 10

        Mark {
          theme: skin
          size: 22
          barColor: window.ask ? skin.red : (window.busy ? skin.accent : skin.dim)
          pulsing: window.busy && !window.ask
        }
        Text {
          text: "CYRUS"
          color: skin.foreground
          font.family: "monospace"
          font.pixelSize: skin.textSize + 4
          font.bold: true
          font.letterSpacing: 3
        }
        Text {
          Layout.fillWidth: true
          text: window.ask ? "waiting for you" : (window.busy ? "working" : "standing by")
          color: skin.dim
          font.family: "monospace"
          font.pixelSize: skin.textSize - 1
        }
        Text {
          visible: window.auto
          text: "AUTOMATIC: approving everything"
          color: skin.red
          font.family: "monospace"
          font.pixelSize: skin.textSize - 1
          font.bold: true
        }
        Button {
          theme: skin
          warn: window.auto
          text: window.auto ? "Mode: Automatic" : "Mode: Manual"
          onClicked: window.toggleAuto()
        }
        Button { theme: skin; text: window.showWork ? "Hide work" : "Show work"; onClicked: window.showWork = !window.showWork }
        Button { theme: skin; text: "New chat"; onClicked: window.newChat() }
      }

      // A change being drafted, so a long wait doesn't look like a crash.
      RowLayout {
        Layout.fillWidth: true
        visible: window.draftText !== ""
        spacing: 8

        Mark {
          theme: skin
          size: 14
          barColor: window.drafting || window.draftReady ? skin.accent : skin.red
          pulsing: window.drafting
        }
        Text {
          text: window.draftText
          color: window.drafting || window.draftReady ? skin.foreground : skin.red
          font.family: "monospace"
          font.pixelSize: skin.textSize - 1
        }
      }

      Item {
        Layout.fillWidth: true
        Layout.fillHeight: true

        ListView {
          id: list
          anchors.fill: parent
          clip: true
          spacing: 0  // each row adds its own, so hidden ones leave no gap
          model: messages
          boundsBehavior: Flickable.StopAtBounds

          delegate: Item {
            id: row
            required property int index
            required property string who
            required property string body
            required property string title
            required property string output
            required property string status
            required property bool open
            required property bool full
            readonly property bool mine: who === "you"
            readonly property bool note: who === "note" || who === "error"
            readonly property bool work: who === "thinking" || who === "tool"
            width: list.width
            visible: !work || window.showWork
            height: !work ? bubble.height + 12 : (window.showWork ? activity.implicitHeight + 12 : 0)

            Work {
              id: activity
              visible: row.work
              width: row.width
              theme: skin
              thinking: row.who === "thinking"
              title: row.title
              body: row.work ? row.body : ""
              output: row.output
              status: row.status
              open: row.open
              full: row.full
              onToggled: messages.setProperty(row.index, "open", !row.open)
              onExpanded: messages.setProperty(row.index, "full", !row.full)
            }

            Rectangle {
              id: bubble
              visible: !row.work
              anchors.right: row.mine ? parent.right : undefined
              width: row.mine ? Math.min(words.implicitWidth + 24, parent.width * 0.85) : parent.width
              height: words.height + (row.mine ? 18 : 0)
              radius: skin.radius
              color: row.mine ? skin.raised : "transparent"

              TextEdit {
                id: words
                x: row.mine ? 12 : 0
                anchors.verticalCenter: parent.verticalCenter
                width: row.mine ? Math.min(implicitWidth, list.width * 0.85 - 24) : bubble.width
                // Plain text only: replies can quote files and web pages.
                textFormat: TextEdit.PlainText
                text: row.work ? "" : (row.who === "note" ? "› " + row.body : row.body)
                wrapMode: TextEdit.Wrap
                readOnly: true
                selectByMouse: true
                selectionColor: skin.selection
                selectedTextColor: skin.foreground
                color: row.who === "error" ? skin.red : (row.who === "note" ? skin.dim : skin.foreground)
                font.family: "monospace"
                font.pixelSize: row.note ? skin.textSize - 2 : skin.textSize
              }
            }
          }
        }

        Column {
          anchors.centerIn: parent
          visible: messages.count === 0
          spacing: 20

          Mark {
            anchors.horizontalCenter: parent.horizontalCenter
            theme: skin
            size: 72
          }
          Text {
            horizontalAlignment: Text.AlignHCenter
            text: "Standing by.\n\nEnter to send · Shift+Enter for a new line\nEsc to stop · Ctrl+N for a new chat\nCtrl+T to hide or show the work\nCtrl+M for Manual or Automatic"
            color: skin.dim
            font.family: "monospace"
            font.pixelSize: skin.textSize
          }
        }
      }

      // The permission question.
      Rectangle {
        Layout.fillWidth: true
        visible: window.ask !== null
        implicitHeight: question.implicitHeight + 24
        radius: skin.radius
        color: skin.raised
        border.width: 2
        border.color: skin.accent

        ColumnLayout {
          id: question
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.top: parent.top
          anchors.margins: 12
          spacing: 10

          Text {
            Layout.fillWidth: true
            textFormat: Text.PlainText
            text: window.ask ? window.ask.title : ""
            wrapMode: Text.Wrap
            color: skin.foreground
            font.family: "monospace"
            font.pixelSize: skin.textSize
            font.bold: true
          }
          Rectangle {
            Layout.fillWidth: true
            implicitHeight: Math.min(detail.implicitHeight + 16, 220)
            color: skin.background
            radius: skin.radius

            Flickable {
              id: scroller
              anchors.fill: parent
              anchors.margins: 8
              clip: true
              contentHeight: detail.implicitHeight
              boundsBehavior: Flickable.StopAtBounds

              TextEdit {
                id: detail
                width: scroller.width
                textFormat: TextEdit.PlainText
                text: window.ask ? window.ask.detail : ""
                onTextChanged: scroller.contentY = 0
                wrapMode: TextEdit.WrapAnywhere
                font.preferShaping: false  // no ligatures: show every character as typed
                readOnly: true
                selectByMouse: true
                color: skin.foreground
                font.family: "monospace"
                font.pixelSize: skin.textSize - 1
              }
            }
          }
          RowLayout {
            spacing: 8
            Text {
              Layout.fillWidth: true
              text: detail.implicitHeight > 204 ? "Scroll to see all of it." : ""
              color: skin.red
              font.family: "monospace"
              font.pixelSize: skin.textSize - 2
            }
            Button { theme: skin; text: "Deny  Esc"; onClicked: window.answer(false) }
            Button { theme: skin; primary: true; text: "Allow  Ctrl+Enter"; onClicked: window.answer(true) }
          }
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: 8

        Rectangle {
          Layout.fillWidth: true
          implicitHeight: Math.min(input.implicitHeight, 160) + 20
          radius: skin.radius
          color: skin.raised
          border.width: 1
          border.color: input.activeFocus ? skin.accent : "transparent"

          Flickable {
            id: typing
            anchors.fill: parent
            anchors.margins: 10
            clip: true
            contentHeight: input.implicitHeight

            TextEdit {
              id: input
              width: typing.width
              focus: true
              textFormat: TextEdit.PlainText
              wrapMode: TextEdit.Wrap
              selectByMouse: true
              selectionColor: skin.selection
              selectedTextColor: skin.foreground
              color: skin.foreground
              font.family: "monospace"
              font.pixelSize: skin.textSize
              onCursorRectangleChanged: {
                if (cursorRectangle.y < typing.contentY) typing.contentY = cursorRectangle.y
                else if (cursorRectangle.y + cursorRectangle.height > typing.contentY + typing.height)
                  typing.contentY = cursorRectangle.y + cursorRectangle.height - typing.height
              }
              Keys.onPressed: event => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && event.modifiers === Qt.NoModifier) {
                  window.send()
                  event.accepted = true
                }
              }

              Text {
                visible: input.text === ""
                text: "Type to CYRUS"
                color: skin.dim
                font: input.font
              }
            }
          }
        }
        Button {
          theme: skin
          primary: !window.busy
          text: window.busy ? "Stop" : "Send"
          onClicked: window.busy ? window.stop() : window.send()
        }
      }
    }
  }
}
