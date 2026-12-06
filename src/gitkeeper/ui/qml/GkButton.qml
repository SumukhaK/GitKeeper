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
        ? (tone === "merge" ? theme.pass : theme.accent)
        : tone === "secondary" ? theme.raised : "transparent"
    property color foreground: filled
        ? (tone === "merge" ? theme.passInk : theme.accentInk)
        : tone === "danger" ? theme.fail
        : tone === "tab" ? theme.muted
        : tone === "ghost" ? theme.ghostText
        : theme.buttonText
    property color stroke: tone === "secondary" ? theme.buttonLine : "transparent"

    implicitHeight: compact ? 26 : 30
    leftPadding: compact ? 10 : 13
    rightPadding: compact ? 10 : 13
    topPadding: 0
    bottomPadding: 0
    font.family: "Segoe UI"
    font.pixelSize: 11
    font.weight: Font.DemiBold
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
        radius: control.tone === "tab" ? 0 : theme.radiusSmall
        color: control.down
            ? (control.fill.a === 0 ? theme.hover : Qt.darker(control.fill, 1.15))
            : control.hovered
            ? (control.fill.a === 0 ? theme.hover : Qt.lighter(control.fill, 1.08))
            : control.fill
        border.color: control.stroke
        border.width: control.stroke.a === 0 ? 0 : 1
    }
}
