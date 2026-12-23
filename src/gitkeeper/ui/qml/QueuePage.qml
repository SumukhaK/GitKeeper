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
    readonly property var allGroups: queueViewModel ? queueViewModel.groups : []
    readonly property var groups: allGroups.filter(group => group.count > 0)
    // Text, so that new counts don't make the chips again and lose the keyboard focus.
    readonly property string chipNames: allGroups.map(group => group.repository).join("\n")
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
        Flow {
            Layout.fillWidth: true; Layout.leftMargin: theme.space12
            spacing: theme.space4
            Repeater {
                model: root.chipNames ? root.chipNames.split("\n") : []
                AbstractButton {
                    id: chip
                    required property string modelData
                    readonly property var group: root.allGroups.find(g => g.repository === modelData)
                    objectName: "queueChip" + modelData
                    checkable: true; checked: group.shown
                    height: 32; leftPadding: theme.space4; rightPadding: theme.space8
                    opacity: group.shown ? 1 : 0.55
                    text: group.name
                    Accessible.role: Accessible.CheckBox; Accessible.checked: group.shown
                    Accessible.name: t["queuePage.show"].replace("{repository}", text)
                    onClicked: root.queueViewModel.toggleRepository(modelData)
                    contentItem: Row {
                        spacing: theme.space8
                        Seal {
                            letters: chip.group.seal; place: chip.group.hue; size: 24
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Caption {
                            text: chip.text; anchors.verticalCenter: parent.verticalCenter
                            font.strikeout: !chip.group.shown
                        }
                    }
                    background: Rectangle {
                        color: "transparent"; radius: theme.radiusControl
                        border.width: chip.visualFocus ? 2 : 0; border.color: theme.ink
                    }
                }
            }
        }
        TextField {
            objectName: "queueFilter"
            Layout.preferredWidth: 190; Layout.preferredHeight: 32
            placeholderText: t["queuePage.filter"]; Accessible.name: placeholderText
            color: theme.ink; placeholderTextColor: theme.ink2
            font.family: theme.sans; font.pixelSize: theme.fontCaption
            onTextEdited: root.queueViewModel.setFilter(text)
            background: Rectangle {
                radius: theme.radiusControl; color: theme.canvas
                border.width: parent.activeFocus ? 2 : 1
                border.color: parent.activeFocus ? theme.ink : theme.controlLine
            }
        }
    }

    Loader {
        Layout.fillWidth: true
        active: !!root.queueViewModel; visible: !!item && item.needed
        sourceComponent: QueueStates { model: root.queueViewModel }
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
        footer: Column {
            id: parked
            readonly property var issues: root.queueViewModel ? root.queueViewModel.parked : []
            property bool expanded: false
            width: ListView.view.width
            visible: issues.length > 0
            BarButton {
                objectName: "queueParked"; tone: "ghost"
                height: 32
                text: t[parked.issues.length === 1 ? "queuePage.parkedOne" : "queuePage.parked"]
                    .replace("{n}", parked.issues.length)
                Accessible.expandable: true; Accessible.expanded: parked.expanded
                onClicked: parked.expanded = !parked.expanded
            }
            Repeater {
                model: parked.expanded ? parked.issues : []
                Caption {
                    required property var modelData
                    objectName: "queueParkedIssue"
                    width: parked.width; leftPadding: theme.space12; topPadding: theme.space4
                    textFormat: Text.PlainText; font.pixelSize: theme.fontCaption
                    text: modelData.name + " · #" + modelData.number + " · " + modelData.title
                }
            }
        }
    }
}
