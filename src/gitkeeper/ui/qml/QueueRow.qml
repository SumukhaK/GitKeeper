import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One task of the queue, drawn from the map the view model builds.
Rectangle {
    id: root
    required property var task
    property int total: 0
    readonly property var t: i18n.strings
    readonly property bool dimmed: task.state === "blocked" || task.state === "stale"
    readonly property string stateText: task.state === "blocked"
        ? t["queuePage.blockedBy"].replace("{n}", task.blockedBy.map(n => "#" + n).join(", "))
        : t["queuePage." + task.state]
    readonly property string accessibleLabel: t["queuePage.row"]
        .replace("{position}", task.position).replace("{total}", total).replace("{n}", task.number)
        .replace("{repository}", task.name).replace("{state}", stateText)
        .replace("{title}", () => task.title)

    objectName: "queueRow" + task.key
    implicitHeight: Math.max(60, line.implicitHeight + 2 * theme.space8)
    radius: theme.radiusControl
    color: task.state === "next" ? theme.s1 : "transparent"
    Accessible.role: Accessible.ListItem
    Accessible.name: accessibleLabel
    Theme { id: theme }

    RowLayout {
        id: line
        anchors.fill: parent
        anchors.leftMargin: theme.space12; anchors.rightMargin: theme.space12
        spacing: theme.space12

        Label {
            Layout.preferredWidth: 26
            horizontalAlignment: Text.AlignRight
            text: root.task.position
            color: theme.ink2; font.family: theme.mono; font.pixelSize: theme.fontCaption
        }
        RepositorySeal { task: root.task }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                Layout.fillWidth: true
                text: root.task.title; textFormat: Text.PlainText; elide: Text.ElideRight
                color: root.dimmed ? theme.ink2 : theme.ink
                font.family: theme.sans; font.pixelSize: theme.fontBody; font.weight: Font.Medium
            }
            Label {
                Layout.fillWidth: true
                text: root.task.meta; textFormat: Text.PlainText; elide: Text.ElideRight
                color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
            }
        }
        Rectangle {
            readonly property bool blocked: root.task.state === "blocked"
            objectName: "queueTag" + root.task.key
            visible: root.task.state !== "ready"
            implicitWidth: tag.implicitWidth + 2 * theme.space8
            implicitHeight: tag.implicitHeight + 4
            radius: theme.radiusChip
            color: blocked ? Qt.alpha(theme.waiting, 0.14) : theme.s3
            Label {
                id: tag
                anchors.centerIn: parent
                text: root.stateText
                color: parent.blocked ? theme.waiting : theme.ink
                font.family: theme.sans; font.pixelSize: theme.fontCaption; font.weight: Font.DemiBold
            }
        }
    }
}
