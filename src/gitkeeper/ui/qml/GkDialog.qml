import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The plain sheet every popup uses: an optional seal, a title, content, then buttons on the right.
Dialog {
    id: root
    property string seal: ""
    property alias actions: actionRow.data

    Theme { id: theme }
    modal: true; standardButtons: Dialog.NoButton
    parent: Overlay.overlay
    // In the middle of the page, which starts below the title bar.
    x: parent ? (parent.width - width) / 2 : 0
    y: parent ? (parent.height + parent.SafeArea.margins.top - height) / 2 : 0
    width: 460; horizontalPadding: theme.space24; verticalPadding: 0; spacing: theme.space20
    palette.window: theme.surface; palette.windowText: theme.text
    palette.text: theme.text; palette.button: theme.raised
    palette.buttonText: theme.text; palette.mid: theme.buttonLine
    palette.highlight: theme.accent; palette.highlightedText: theme.accentInk

    background: Rectangle {
        objectName: root.objectName + "Sheet"
        color: theme.s2; radius: theme.radiusDialog
        border.width: 1; border.color: theme.controlLine
    }

    header: Control {
        padding: theme.space24; bottomPadding: 0
        contentItem: RowLayout {
            spacing: theme.space12
            Rectangle {
                visible: root.seal !== ""
                implicitWidth: 30; implicitHeight: 30; radius: 7
                color: theme.shu
                Text {
                    objectName: root.objectName + "Seal"
                    anchors.centerIn: parent
                    text: root.seal; color: theme.canvas; font.pixelSize: 17
                    Accessible.ignored: true
                }
            }
            Label {
                objectName: root.objectName + "Title"
                Layout.fillWidth: true
                text: root.title; textFormat: Text.PlainText; wrapMode: Text.Wrap
                color: theme.ink; font.family: theme.sans
                font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
            }
        }
    }

    footer: Control {
        padding: theme.space24; topPadding: 0
        contentItem: RowLayout {
            id: actionRow
            spacing: theme.space8
            Item { Layout.fillWidth: true }
        }
    }
}
