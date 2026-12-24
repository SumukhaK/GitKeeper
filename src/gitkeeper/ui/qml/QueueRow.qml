import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One task of the queue, drawn from the map the view model builds.
Rectangle {
    id: root
    required property var task
    property int total: 0
    property bool held: false
    property alias grip: grip
    readonly property var t: i18n.strings
    readonly property bool dimmed: task.state === "blocked" || task.state === "stale"
    readonly property string stateText: task.state === "blocked"
        ? task.blockedBy.length === 0 ? t["phase.blocked"]  // the numbers are not known yet
        : t["queuePage.blockedBy"].replace("{n}", task.blockedBy.map(n => "#" + n).join(", "))
        : t["queuePage." + task.state]
    readonly property string accessibleLabel: t["queuePage.row"]
        .replace("{position}", task.position).replace("{total}", total).replace("{n}", task.number)
        .replace("{repository}", task.name).replace("{state}", stateText)
        .replace("{title}", () => task.title)

    signal moreRequested()

    objectName: "queueRow" + task.key
    implicitHeight: Math.max(60, line.implicitHeight + 2 * theme.space8)
    radius: theme.radiusControl
    color: held ? theme.s3 : task.state === "next" ? theme.s1 : "transparent"
    border.width: activeFocus ? 2 : 0; border.color: theme.ink
    Accessible.role: Accessible.ListItem; Accessible.name: accessibleLabel
    Theme { id: theme }

    component Words: Label {
        textFormat: Text.PlainText; elide: Text.ElideRight
        color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
    }

    RowLayout {
        id: line
        anchors.fill: parent
        anchors.leftMargin: theme.space12; anchors.rightMargin: theme.space12
        spacing: theme.space12

        DragGrip { id: grip; objectName: "queueGrip" + root.task.key }
        Words {
            Layout.preferredWidth: 26; horizontalAlignment: Text.AlignRight
            text: root.task.position; font.family: theme.mono
        }
        Seal { letters: root.task.seal; place: root.task.hue; size: 24 }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Words {
                Layout.fillWidth: true
                text: root.task.title; color: root.dimmed ? theme.ink2 : theme.ink
                font.pixelSize: theme.fontBody; font.weight: Font.Medium
            }
            Words { Layout.fillWidth: true; text: root.task.meta }
        }
        Rectangle {
            readonly property bool blocked: root.task.state === "blocked"
            objectName: "queueTag" + root.task.key
            visible: root.task.state !== "ready"
            implicitWidth: tag.implicitWidth + 2 * theme.space8
            implicitHeight: tag.implicitHeight + 4
            radius: theme.radiusChip
            color: blocked ? Qt.alpha(theme.waiting, 0.14) : theme.s3
            Words {
                id: tag
                anchors.centerIn: parent
                text: root.stateText; font.weight: Font.DemiBold
                color: parent.blocked ? theme.waiting : theme.ink
            }
        }
        GkButton {
            objectName: "queueMore" + root.task.key
            Layout.preferredHeight: 32
            focusPolicy: Qt.NoFocus  // the list is one tab stop; Shift+F10 opens this menu
            tone: "ghost"; text: t["queuePage.more"]
            Accessible.name: text + ": " + root.task.title
            onClicked: root.moreRequested()
        }
    }
}
