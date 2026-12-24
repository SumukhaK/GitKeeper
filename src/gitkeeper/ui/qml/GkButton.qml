import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: control

    Theme { id: theme }

    property string tone: "secondary"
    property string badge: ""
    property bool compact: false

    readonly property bool filled: tone === "primary" || tone === "merge"

    property color fill: filled
        ? (tone === "merge" ? theme.pass : theme.ink) : "transparent"
    property color foreground: filled
        ? (tone === "merge" ? theme.passInk : theme.canvas)
        : tone === "danger" ? theme.fail
        : tone === "tab" ? theme.muted
        : tone === "ghost" ? theme.ghostText
        : theme.buttonText
    property color stroke: tone === "secondary" ? theme.controlLine : "transparent"

    implicitHeight: compact || tone === "tab" ? 32 : 36
    leftPadding: compact ? 10 : 13
    rightPadding: compact ? 10 : 13
    topPadding: 0
    bottomPadding: 0
    font.family: theme.sans
    font.pixelSize: 13
    font.weight: Font.Medium
    opacity: enabled ? 1 : 0.45

    contentItem: RowLayout {
        spacing: 6

        Text {
            Layout.alignment: Qt.AlignVCenter
            text: control.text
            color: control.foreground
            font: control.font
            elide: Text.ElideRight
        }

        Text {
            Layout.alignment: Qt.AlignVCenter
            visible: control.badge !== ""
            text: control.badge
            color: theme.dim
            font.family: theme.mono
            font.pixelSize: 10
        }
    }

    background: Rectangle {
        radius: control.tone === "tab" ? 0 : theme.radiusControl
        color: control.down
            ? (control.fill.a === 0 ? theme.hover : Qt.darker(control.fill, 1.15))
            : control.hovered
            ? (control.fill.a === 0 ? theme.hover : Qt.lighter(control.fill, 1.08))
            : control.fill
        border.color: control.stroke
        border.width: control.stroke.a === 0 ? 0 : 1

        Rectangle {
            objectName: "focusRing"
            anchors.fill: parent; anchors.margins: -4
            visible: control.visualFocus
            color: "transparent"; radius: parent.radius + 4
            border.width: 2; border.color: theme.ink
        }
    }
}
