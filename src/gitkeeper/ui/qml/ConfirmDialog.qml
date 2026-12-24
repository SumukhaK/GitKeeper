import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Asks for one confirmation: a seal, a title, a text and two buttons.
GkDialog {
    id: root
    property string seal: ""
    property string body: ""
    property string confirmText: ""
    property bool motionEnabled: true
    property alias cancelButton: cancel
    property alias confirmButton: confirm
    signal confirmed()

    width: 460; horizontalPadding: theme.space24; verticalPadding: 0; spacing: theme.space20
    focus: true
    onOpened: cancel.forceActiveFocus(Qt.TabFocusReason)
    enter: Transition {
        NumberAnimation {
            property: "opacity"; from: 0; to: 1; duration: root.motionEnabled ? 120 : 0
        }
    }
    Theme { id: theme }

    background: Rectangle {
        objectName: root.objectName + "Sheet"
        color: theme.s2; radius: theme.radiusDialog
        border.width: 1; border.color: theme.controlLine
    }

    header: RowLayout {
        spacing: theme.space12
        Rectangle {
            Layout.leftMargin: theme.space24; Layout.topMargin: theme.space24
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
            Layout.topMargin: theme.space24; Layout.rightMargin: theme.space24
            text: root.title; textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink; font.family: theme.sans
            font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
        }
    }

    contentItem: Label {
        objectName: root.objectName + "Text"
        text: root.body; textFormat: Text.PlainText; wrapMode: Text.Wrap
        color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontBody
        lineHeight: 20; lineHeightMode: Text.FixedHeight
    }

    footer: RowLayout {
        spacing: theme.space8
        Item { Layout.fillWidth: true }
        GkButton {
            id: cancel
            Layout.bottomMargin: theme.space24
            text: i18n.strings["reviews.cancel"]; tone: "secondary"
            onClicked: root.close()
        }
        GkButton {
            id: confirm
            Layout.bottomMargin: theme.space24; Layout.rightMargin: theme.space24
            text: root.confirmText; tone: "primary"
            onClicked: {
                root.confirmed()
                root.close()
            }
        }
    }
}
