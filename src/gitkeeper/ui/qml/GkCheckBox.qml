import QtQuick
import QtQuick.Controls

// A check box whose box stands in line with the fields above it. Its text wraps.
CheckBox {
    id: control
    Theme { id: theme }
    padding: 0; verticalPadding: 4; spacing: theme.space8
    font.family: theme.sans; font.pixelSize: theme.fontCaption

    indicator: Rectangle {
        y: control.topPadding + (control.availableHeight - height) / 2
        implicitWidth: 18; implicitHeight: 18
        radius: theme.radiusChip; color: control.checked ? theme.matcha : theme.inset
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? theme.accent : control.checked ? theme.matcha : theme.controlLine
        Text {
            anchors.centerIn: parent
            visible: control.checked
            text: "✓"; color: theme.passInk; font.pixelSize: 13; font.bold: true
        }
    }
    contentItem: Text {
        leftPadding: control.indicator.width + control.spacing
        text: control.text; textFormat: Text.PlainText; wrapMode: Text.Wrap
        color: theme.ink2; font: control.font; verticalAlignment: Text.AlignVCenter
    }
}
