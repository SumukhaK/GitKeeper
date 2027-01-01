import QtQuick
import QtQuick.Layouts

// One Home card: its name and its own buttons, and below them always two rows, each with one job.
Item {
    id: root
    // Two maps of the view model, new ones every second. A Repeater would build its rows again
    // each time and lose the keyboard focus, so the two rows are fixed.
    property var rows: []
    property string roleName: ""
    // How the two rows stand, in words.
    property string summary: ""
    // What the button in the header says; the first row's own button gives way to it.
    property string start: ""
    property bool motionEnabled: true
    property bool lit: false
    property var repositories: []
    signal startClicked()
    signal primaryClicked(var job)
    signal secondaryClicked(var job)
    signal queueClicked()

    readonly property var moods: [first.mood, second.mood]
    // A problem marks its own row only, so a healthy job beside it doesn't look stuck.
    readonly property string edge: ["needsYou", "ready", "working"]
        .find(edge => first.edge === edge || second.edge === edge) ?? "none"
    readonly property color edgeColor: edge === "working" ? theme.workingEdge
        : edge === "needsYou" ? theme.needsYou
        : edge === "ready" ? theme.ready : theme.hairline

    implicitHeight: content.implicitHeight + 19
    Accessible.role: Accessible.Grouping
    Accessible.name: [roleName, summary].filter(Boolean).join(", ")
    Theme { id: theme }

    CardSurface {
        objectName: "roleCardEdge"
        anchors.fill: parent
        edge: root.edgeColor
        edgeWidth: root.edge === "none" ? 0 : 1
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
                text: [root.roleName, root.summary].filter(Boolean).join(" · ")
                color: theme.ink2; font.pixelSize: 13; elide: Text.ElideRight
            }
            GkButton {
                objectName: "roleCardStart"
                visible: text !== ""
                Layout.preferredHeight: 32
                text: root.start; tone: "primary"
                Accessible.name: text
                onClicked: root.startClicked()
            }
            GkButton {
                objectName: "roleCardQueue"
                visible: text !== ""
                Layout.preferredHeight: 32
                text: root.rows[0]?.queue || ""; tone: "secondary"
                Accessible.name: text
                onClicked: root.queueClicked()
            }
        }
        RoleRow {
            id: first
            objectName: "roleCardRow1"
            Layout.fillWidth: true
            job: root.start ? Object.assign({}, root.rows[0], { primary: "" }) : root.rows[0] ?? ({})
            roleName: root.roleName; repositories: root.repositories
            motionEnabled: root.motionEnabled
            onPrimaryClicked: root.primaryClicked(job)
            onSecondaryClicked: root.secondaryClicked(job)
            onQueueClicked: root.queueClicked()
        }
        Rectangle {
            Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16
            implicitHeight: 1
            color: theme.hairline
        }
        RoleRow {
            id: second
            objectName: "roleCardRow2"
            Layout.fillWidth: true
            job: root.rows[1] ?? ({})
            roleName: root.roleName; repositories: root.repositories
            motionEnabled: root.motionEnabled
            onPrimaryClicked: root.primaryClicked(job)
            onSecondaryClicked: root.secondaryClicked(job)
            onQueueClicked: root.queueClicked()
        }
    }
}
