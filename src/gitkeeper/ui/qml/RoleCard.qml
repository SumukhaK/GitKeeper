import QtQuick
import QtQuick.Layouts

// One Home card: its name and its own buttons, and below them the job the view model describes.
Item {
    id: root
    property var card: ({})
    property string roleName: ""
    // What the button in the header says; the job's own button gives way to it.
    property string start: ""
    property bool motionEnabled: true
    property bool lit: false
    property alias repositories: row.repositories
    signal primaryClicked()
    signal secondaryClicked()
    signal queueClicked()

    readonly property string edge: row.edge
    readonly property string mood: row.mood
    readonly property color edgeColor: edge === "working" ? theme.workingEdge
        : edge === "needsYou" ? theme.needsYou
        : edge === "problem" ? theme.problem
        : edge === "ready" ? theme.ready : theme.hairline
    readonly property string accessibleLabel: [roleName, row.spoken].filter(Boolean).join(", ")

    implicitHeight: content.implicitHeight + 19
    activeFocusOnTab: true
    Accessible.role: Accessible.Grouping
    Accessible.name: accessibleLabel
    Theme { id: theme }

    CardSurface {
        objectName: "roleCardEdge"
        anchors.fill: parent
        edge: root.edgeColor
        edgeWidth: root.activeFocus ? 2 : root.edge === "none" ? 0 : 1
        lit: root.lit; motionEnabled: root.motionEnabled
    }

    ColumnLayout {
        id: content
        anchors.left: parent.left; anchors.right: parent.right
        y: 8
        spacing: 0

        RowLayout {
            Layout.leftMargin: 16; Layout.rightMargin: 16
            Layout.preferredHeight: 34
            spacing: 8
            RoleRow.DipLabel {
                objectName: "roleCardName"
                Layout.fillWidth: true
                text: root.roleName
                color: theme.muted; font.pixelSize: 13; elide: Text.ElideRight
            }
            GkButton {
                objectName: "roleCardStart"
                visible: text !== ""
                Layout.preferredHeight: 32
                text: root.start; tone: "primary"
                Accessible.name: text
                onClicked: root.primaryClicked()
            }
            GkButton {
                objectName: "roleCardQueue"
                visible: text !== ""
                Layout.preferredHeight: 32
                text: root.card.queue || ""; tone: "secondary"
                Accessible.name: text
                onClicked: root.queueClicked()
            }
        }
        RoleRow {
            id: row
            Layout.fillWidth: true
            job: root.start ? Object.assign({}, root.card, { primary: "" }) : root.card
            motionEnabled: root.motionEnabled
            onPrimaryClicked: root.primaryClicked()
            onSecondaryClicked: root.secondaryClicked()
            onQueueClicked: root.queueClicked()
        }
    }
}
