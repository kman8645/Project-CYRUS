// The current Omarchy theme: colors, font size and rounded corners, updated live.
import QtQuick
import Quickshell
import Quickshell.Io

Item {
  id: root

  readonly property string current: Quickshell.env("CYRUS_THEME") || Quickshell.env("HOME") + "/.local/state/omarchy/current"

  property var colors: ({})
  property int radius: 0
  property int textSize: 14

  function pick(name, fallback) { return colors[name] || fallback }

  readonly property color background: pick("background", "#101315")
  readonly property color foreground: pick("foreground", "#cacccc")
  readonly property color accent: pick("accent", "#7b8ff2")
  readonly property color raised: pick("lighter_background", Qt.tint(background, Qt.alpha(foreground, 0.07)))
  readonly property color dim: pick("dark_foreground", Qt.tint(background, Qt.alpha(foreground, 0.6)))
  readonly property color selection: pick("selection", Qt.alpha(accent, 0.5))
  readonly property color red: pick("red", "#f2596c")
  readonly property color accentText: (0.299 * accent.r + 0.587 * accent.g + 0.114 * accent.b) > 0.55 ? "#101010" : "#ffffff"

  function readColors(text) {
    var found = {}
    var lines = text.split("\n")
    for (let i = 0; i < lines.length; i++) {
      const m = lines[i].match(/^\s*([a-z_]+)\s*=\s*["']?(#[0-9a-fA-F]{6})\b/)
      if (m) found[m[1]] = m[2]
    }
    if (found.background) colors = found
  }

  function reload() {
    paletteFile.reload()
    rounding.running = true
  }

  FileView {
    id: paletteFile
    path: root.current + "/theme/colors.toml"
    watchChanges: true
    onFileChanged: reload()
    onLoaded: root.readColors(text())
  }

  // Switching themes replaces the whole theme folder, but rewrites this file in place.
  FileView {
    path: root.current + "/theme.name"
    watchChanges: true
    onFileChanged: { reload(); later.restart() }
  }
  Timer { id: later; interval: 600; onTriggered: root.reload() }

  FileView {
    path: Quickshell.env("HOME") + "/.config/omarchy/shell.toml"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: {
      var m = text().match(/base-size\s*=\s*(\d+)/)
      if (m) root.textSize = Number(m[1]) + 2
    }
  }

  Process {
    id: rounding
    running: true
    command: ["hyprctl", "-j", "getoption", "decoration:rounding"]
    stdout: StdioCollector {
      onStreamFinished: {
        try { root.radius = JSON.parse(text).int || 0 } catch (e) {}
      }
    }
  }
}
