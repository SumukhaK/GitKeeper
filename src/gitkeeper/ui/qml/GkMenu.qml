import QtQuick
import QtQuick.Controls

// The menu every page uses: a rounded sheet, filled with GkMenu.Entry rows.
Menu {
    id: root
    Theme { id: theme }
    readonly property real widestEntry: {
        let widest = 0
        for (let at = 0; at < count; at++) widest = Math.max(widest, itemAt(at).implicitWidth)
        return widest
    }
    implicitWidth: Math.max(200, Math.ceil(widestEntry) + leftPadding + rightPadding)
    padding: theme.space4; margins: theme.space8

    background: Rectangle {
        color: theme.s2; radius: theme.radiusControl
        border.width: 1; border.color: theme.controlLine
    }

    component Entry: MenuItem {
        id: entry
        Theme { id: look }
        implicitHeight: 36
        leftPadding: look.space12; rightPadding: look.space12
        font.family: look.sans; font.pixelSize: look.fontBody
        opacity: enabled ? 1 : 0.45
        Accessible.name: text
        contentItem: Text {
            text: entry.text; textFormat: Text.PlainText; font: entry.font
            color: entry.highlighted ? look.accentInk : look.ink
            verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
        }
        background: Rectangle {
            radius: look.radiusSmall
            color: entry.highlighted ? look.accent : "transparent"
        }
    }
}
