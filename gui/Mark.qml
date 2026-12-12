// The CYRUS symbol (cyrus.svg without its square) in theme colors. The bar shows status.
import QtQuick
import QtQuick.Shapes

Item {
  id: root

  required property Theme theme
  property real size: 22
  property color barColor: theme.dim
  property bool pulsing: false

  implicitWidth: size
  implicitHeight: size

  // Drawn in cyrus.svg's coordinates. The shape is 180 units tall, centered on (125, 128).
  Item {
    width: 256
    height: 256
    transformOrigin: Item.TopLeft
    scale: root.size / 180
    x: root.width / 2 - 125 * scale
    y: root.height / 2 - 128 * scale

    Shape {
      anchors.fill: parent
      preferredRendererType: Shape.CurveRenderer

      ShapePath {
        strokeColor: root.theme.accent
        strokeWidth: 28
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        PathSvg { path: "M 181.5 74.5 A 76 76 0 1 0 181.5 181.5" }
      }
    }

    Rectangle {
      x: 108
      y: 114
      width: 104
      height: 28
      radius: 14
      antialiasing: true
      color: root.barColor
      SequentialAnimation on opacity {
        running: root.pulsing
        loops: Animation.Infinite
        alwaysRunToEnd: true
        NumberAnimation { to: 0.25; duration: 500 }
        NumberAnimation { to: 1; duration: 500 }
      }
    }
  }
}
