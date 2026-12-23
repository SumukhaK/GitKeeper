import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Every problem on one page. It is not a tab: Back and Esc return to the page that opened it.
ColumnLayout {
    id: root
    property var problems: null
    property bool active: false
    readonly property var t: i18n.strings
    readonly property bool solved: !!problems && problems.showSolved
    readonly property string exportHint: t["diagnostics.exportLater"]
    signal backRequested()

    objectName: "diagnosticsPage"
    spacing: theme.space12
    onActiveChanged: if (problems) {
        problems.listing = active
        if (active) problems.showSolved = false
    }
    Theme { id: theme }

    component Caption: Label {
        color: theme.ink2; elide: Text.ElideRight; textFormat: Text.PlainText
        font.family: theme.sans; font.pixelSize: theme.fontCaption
    }
    component BarButton: GkButton { Layout.preferredHeight: 32; Accessible.name: text }
    component Choice: BarButton {
        property bool current: false
        tone: current ? "secondary" : "ghost"
        Accessible.role: Accessible.RadioButton; Accessible.checked: current
    }

    RowLayout {
        spacing: theme.space12
        BarButton {
            objectName: "diagnosticsBack"; text: t["diagnostics.back"]
            onClicked: root.backRequested()
        }
        Caption {
            Layout.fillWidth: true
            text: t["diagnostics.title"]; Accessible.role: Accessible.Heading
            color: theme.ink; font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
        }
        BarButton {
            objectName: "diagnosticsFolder"; text: t["diagnostics.folder"]
            onClicked: root.problems.openLogs()
        }
        BarButton {
            objectName: "diagnosticsExport"; text: t["diagnostics.export"]
            enabled: false
            Accessible.description: root.exportHint
            HoverHandler { id: exportHover }
            ToolTip {
                objectName: "diagnosticsExportTip"
                visible: exportHover.hovered; text: root.exportHint
            }
        }
    }

    RowLayout {
        spacing: theme.space4
        Caption {
            Layout.fillWidth: true
            text: t["diagnostics.problems"]; Accessible.role: Accessible.Heading
            color: theme.ink; font.pixelSize: theme.fontHeading; font.weight: Font.DemiBold
        }
        Choice {
            objectName: "diagnosticsOpen"; current: !root.solved
            text: t["diagnostics.open"].replace("{n}", root.problems ? root.problems.openCount : 0)
            onClicked: root.problems.showSolved = false
        }
        Choice {
            objectName: "diagnosticsSolved"; current: root.solved
            text: t["diagnostics.solved"]
            onClicked: root.problems.showSolved = true
        }
    }

    ListView {
        id: list
        objectName: "diagnosticsList"
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1
        clip: true; boundsBehavior: Flickable.StopAtBounds
        model: root.problems ? root.problems.problems : []
        activeFocusOnTab: true
        Accessible.role: Accessible.List; Accessible.name: t["diagnostics.problems"]
        Keys.onReturnPressed: if (currentItem) currentItem.show()
        Keys.onEnterPressed: if (currentItem) currentItem.show()
        ScrollBar.vertical: ScrollBar {}
        Caption {
            objectName: "diagnosticsEmpty"
            anchors.centerIn: parent
            visible: list.count === 0
            text: t["diagnostics.empty"]
        }
        delegate: Rectangle {
            id: entry
            required property var modelData
            required property int index
            function show() { root.problems.open(modelData.id) }
            objectName: "problemRow" + modelData.id
            width: ListView.view.width; height: 56
            radius: theme.radiusSmall
            color: list.activeFocus && ListView.isCurrentItem ? theme.raised : "transparent"
            Accessible.role: Accessible.ListItem
            Accessible.name: [modelData.word, modelData.sentence, modelData.meta].join(", ")
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: theme.space12; anchors.rightMargin: theme.space12
                spacing: theme.space12
                Rectangle {
                    width: 9; height: 9; radius: 4.5
                    color: entry.modelData.severity === "stopped" ? theme.fail : theme.waiting
                }
                ColumnLayout {
                    spacing: 2
                    Caption {
                        Layout.fillWidth: true
                        text: entry.modelData.sentence
                        color: theme.ink; font.pixelSize: theme.fontBody
                    }
                    Caption {
                        Layout.fillWidth: true
                        text: entry.modelData.word + " · " + entry.modelData.meta
                    }
                }
                // The list is one tab stop: Up, Down and Enter do the same from the keyboard.
                BarButton {
                    objectName: "problemRowDetails"
                    text: t["details.show"]; focusPolicy: Qt.NoFocus
                    Accessible.name: t["details.about"].replace("{what}", entry.modelData.sentence)
                    onClicked: {
                        list.currentIndex = entry.index
                        list.forceActiveFocus()
                        entry.show()
                    }
                }
            }
        }
    }

    RunsTable {
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 1
        problems: root.problems
    }
}
