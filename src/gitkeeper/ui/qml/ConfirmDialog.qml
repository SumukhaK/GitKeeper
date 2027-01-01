import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Asks for one confirmation: a seal, a title, facts in two columns, two buttons.
GkDialog {
    id: root
    property var facts: []  // {name, label, value, mono, tone}
    property string confirmText: ""
    property bool motionEnabled: true
    property alias cancelButton: cancel
    property alias confirmButton: confirm
    signal confirmed()

    focus: true
    onOpened: cancel.forceActiveFocus(Qt.TabFocusReason)
    enter: Transition {
        NumberAnimation {
            property: "opacity"; from: 0; to: 1; duration: root.motionEnabled ? 120 : 0
        }
    }
    Theme { id: theme }

    contentItem: ColumnLayout {
        spacing: theme.space12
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
                    color: fact.modelData.tone === "warning" ? theme.waiting : theme.ink
                    font.pixelSize: 13
                    font.family: fact.modelData.mono ? theme.mono : theme.sans
                }
            }
        }
    }

    actions: [
        GkButton {
            id: cancel
            text: i18n.strings["reviews.cancel"]; tone: "secondary"
            onClicked: root.close()
        },
        GkButton {
            id: confirm
            text: root.confirmText; tone: "primary"
            onClicked: {
                root.confirmed()
                root.close()
            }
        }
    ]
}
