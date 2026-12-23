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

    component Caption: Label {
        color: theme.ink2; elide: Text.ElideRight
        font.family: theme.sans; font.pixelSize: theme.fontBody
    }
    component BarButton: GkButton { Layout.preferredHeight: 32; Accessible.name: text }

    RowLayout {
        spacing: theme.space12
        BarButton {
            objectName: "queueBack"; text: t["queuePage.back"]
            onClicked: root.backRequested()
        }
        Caption {
            text: t["queuePage.title"]; Accessible.role: Accessible.Heading
            color: theme.ink; font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
        }
        Caption {
            objectName: "queueSubtitle"
            Layout.fillWidth: true
            text: t[root.groups.length > 1 ? "queuePage.waitingIn" : "queuePage.waiting"]
                .replace("{n}", root.total).replace("{repositories}", root.groups.length)
        }
        BarButton {
            objectName: "queueRefresh"; text: t["quota.refresh"]
            enabled: !!root.queueViewModel && !root.queueViewModel.loading
            onClicked: root.queueViewModel.refresh()
        }
    }

    RowLayout {
        spacing: theme.space4
        Repeater {
            model: ["mixed", "grouped"]
            BarButton {
                required property string modelData
                readonly property bool current: root.grouped === (modelData === "grouped")
                objectName: "queueMode_" + modelData
                text: t["queuePage." + modelData]
                tone: current ? "secondary" : "ghost"
                Accessible.role: Accessible.RadioButton; Accessible.checked: current
                onClicked: root.queueViewModel.setMode(modelData)
            }
        }
    }

    ListView {
        objectName: "queueList"
        Layout.fillWidth: true; Layout.fillHeight: true
        clip: true; boundsBehavior: Flickable.StopAtBounds
        model: root.rows
        Accessible.role: Accessible.List; Accessible.name: t["queuePage.title"]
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
                height: 44; spacing: theme.space12
                Seal { letters: entry.modelData.seal; place: entry.modelData.hue; size: 24 }
                Caption { text: entry.modelData.name; color: theme.ink; font.weight: Font.DemiBold }
                Caption {
                    text: root.groups.filter(g => g.repository === entry.modelData.repository).map(g => g.count).join()
                    font.pixelSize: theme.fontCaption
                }
            }
            QueueRow { width: parent.width; task: entry.modelData; total: root.total }
        }
    }
}
