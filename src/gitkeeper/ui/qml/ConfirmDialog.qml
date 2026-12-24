import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Asks for one confirmation: a seal, a title, facts in two columns, two buttons.
GkDialog {
    id: root
    property string seal: ""
    property var facts: []  // {name, label, value, mono}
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

    contentItem: ColumnLayout {
        spacing: theme.space8
        Repeater {
            model: root.facts
            RowLayout {
                id: fact
                required property var modelData
                spacing: theme.space16
                Label {
                    Layout.preferredWidth: 72; Layout.alignment: Qt.AlignTop
                    text: fact.modelData.label
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: 13
                }
                Label {
                    objectName: root.objectName + fact.modelData.name
                    Layout.fillWidth: true
                    text: fact.modelData.value; textFormat: Text.PlainText
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                    color: theme.ink; font.pixelSize: 13
                    font.family: fact.modelData.mono ? theme.mono : theme.sans
                }
            }
        }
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
