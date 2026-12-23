import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    property var queueViewModel
    property bool active: false
    readonly property var t: i18n.strings
    readonly property bool grouped: !!queueViewModel && queueViewModel.mode === "grouped"
    readonly property var rows: queueViewModel ? queueViewModel.rows : []
    readonly property int total: queueViewModel ? queueViewModel.count : 0
    readonly property var groups: queueViewModel
        ? queueViewModel.groups.filter(group => group.count > 0) : []
    signal backRequested()

    onActiveChanged: if (queueViewModel) active ? queueViewModel.refresh() : queueViewModel.markSeen()
    spacing: theme.space12
    Theme { id: theme }

    RowLayout {
        spacing: theme.space12
        GkButton {
            objectName: "queueBack"
            Layout.preferredHeight: 32
            text: t["queuePage.back"]; Accessible.name: text
            onClicked: root.backRequested()
        }
        Label {
            text: t["queuePage.title"]
            color: theme.ink
            font.family: theme.sans; font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
            Accessible.role: Accessible.Heading
        }
        Label {
            objectName: "queueSubtitle"
            Layout.fillWidth: true
            text: t[root.groups.length > 1 ? "queuePage.waitingIn" : "queuePage.waiting"]
                .replace("{n}", root.total).replace("{repositories}", root.groups.length)
            color: theme.ink2; elide: Text.ElideRight
            font.family: theme.sans; font.pixelSize: theme.fontBody
        }
        GkButton {
            objectName: "queueRefresh"
            Layout.preferredHeight: 32
            text: t["quota.refresh"]; Accessible.name: text
            enabled: !!root.queueViewModel && !root.queueViewModel.loading
            onClicked: root.queueViewModel.refresh()
        }
    }

    RowLayout {
        spacing: theme.space4
        Repeater {
            model: ["mixed", "grouped"]
            GkButton {
                required property string modelData
                readonly property bool current: root.grouped === (modelData === "grouped")
                objectName: "queueMode_" + modelData
                Layout.preferredHeight: 32
                text: t["queuePage." + modelData]
                tone: current ? "secondary" : "ghost"
                Accessible.name: text
                Accessible.role: Accessible.RadioButton
                Accessible.checked: current
                onClicked: root.queueViewModel.setMode(modelData)
            }
        }
    }

    ListView {
        objectName: "queueList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        model: root.rows
        boundsBehavior: Flickable.StopAtBounds
        Accessible.role: Accessible.List
        Accessible.name: t["queuePage.title"]
        ScrollBar.vertical: ScrollBar {}
        delegate: Column {
            id: entry
            required property var modelData
            required property int index
            readonly property bool startsGroup: root.grouped
                && (index === 0 || root.rows[index - 1].repository !== modelData.repository)
            width: ListView.view.width
            RowLayout {
                objectName: "queueGroup" + entry.modelData.repository
                visible: entry.startsGroup
                height: 44
                spacing: theme.space12
                RepositorySeal { task: entry.modelData }
                Label {
                    text: entry.modelData.name
                    color: theme.ink
                    font.family: theme.sans; font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                }
                Label {
                    text: (root.groups.find(g => g.repository === entry.modelData.repository) || {count: ""}).count
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
                }
            }
            QueueRow { width: parent.width; task: entry.modelData; total: root.total }
        }
    }
}
