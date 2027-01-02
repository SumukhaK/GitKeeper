import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// One list of models in the order they are tried, with its hint and what changes it.
Rectangle {
    id: root
    // The first part of the names that tests find its controls by.
    property string name
    property string title
    property string hint
    property var rows: []
    property var catalog: []
    property var settingsViewModel: null
    readonly property bool canAdd: root.catalog.length > 0
        || (root.settingsViewModel ? root.settingsViewModel.engines.some(
            function (e) { return e.name !== "opencode" }) : false)
    readonly property var t: i18n.strings
    readonly property var stateKeys: ({ ready: "settings.modelReady", resting: "settings.modelBack",
        missing: "settings.notInPlan", engine_missing: "settings.engineMissing",
        engine_update: "settings.engineUpdate", engine_repair: "settings.engineRepair" })
    readonly property var stateInks: ({ ready: theme.matcha, resting: theme.kincha, missing: theme.beni,
        engine_missing: theme.beni, engine_update: theme.kincha, engine_repair: theme.kincha })
    signal addWanted(Item opener)
    signal moveWanted(int index, int delta)
    signal removeWanted(int index)

    objectName: name + "List"
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: title
    Theme { id: theme }

    component Tag: Label {
        property color ink: theme.ink2
        property color fill: theme.s3
        leftPadding: 8; rightPadding: 8; topPadding: 3; bottomPadding: 3
        color: ink; font.family: theme.sans; font.pixelSize: theme.fontCaption
        background: Rectangle { radius: theme.radiusChip; color: parent.fill }
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space8
        RowLayout {
            Label {
                Layout.fillWidth: true
                text: root.title; elide: Text.ElideRight
                color: theme.ink; font.family: theme.sans
                font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading; Accessible.name: text
            }
            GkButton {
                id: addButton
                objectName: root.name + "Add"
                text: t["settings.addModel"]; compact: true
                visible: root.canAdd
                readonly property string accessibleLabel: root.title + ": " + text
                Accessible.name: accessibleLabel
                onClicked: root.addWanted(addButton)
            }
        }
        Label {
            Layout.fillWidth: true
            text: root.hint; wrapMode: Text.Wrap
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
        Repeater {
            model: root.rows
            delegate: RowLayout {
                id: row
                required property var modelData
                required property int index
                objectName: root.name + "Model" + index
                spacing: theme.space8
                Label {
                    text: row.index + 1
                    color: theme.ink3; font.family: theme.mono; font.pixelSize: theme.fontCaption
                    Accessible.ignored: true
                }
                GridLayout {
                    columns: root.width < 600 ? 1 : 2
                    columnSpacing: theme.space8; rowSpacing: theme.space4
                    Label {
                        objectName: root.name + "Name" + row.index
                        Layout.fillWidth: true
                        readonly property string accessibleLabel: (row.index + 1) + ". " + text
                            + ", " + row.modelData.engine + ", " + stateTag.text
                        text: row.modelData.model
                        textFormat: Text.PlainText; elide: Text.ElideMiddle
                        color: theme.ink; font.family: theme.mono; font.pixelSize: 13
                        Accessible.name: accessibleLabel
                    }
                    RowLayout {
                        spacing: theme.space8
                        Tag { objectName: root.name + "Engine" + row.index; text: row.modelData.engine }
                        FontMetrics { id: stateFont; font: stateTag.font }
                        Tag {
                            id: stateTag
                            objectName: root.name + "State" + row.index
                            Layout.fillWidth: true; Layout.maximumWidth: Math.ceil(implicitWidth)
                            // Room for its longest word, so that only the spaces can break.
                            Layout.minimumWidth: leftPadding + rightPadding
                                + Math.ceil(Math.max(...text.split(" ").map(word => stateFont.advanceWidth(word))))
                            wrapMode: Text.Wrap
                            text: t[root.stateKeys[row.modelData.state]].replace("{time}", row.modelData.back)
                            ink: root.stateInks[row.modelData.state]
                            fill: Qt.alpha(ink, 0.12)
                        }
                    }
                }
                GkButton {
                    objectName: root.name + "MoveUp" + row.index
                    text: "↑"; tone: "ghost"; compact: true
                    readonly property string accessibleLabel: t["settings.moveUpNamed"].replace("{name}", row.modelData.id)
                    enabled: row.index > 0
                    Accessible.name: accessibleLabel
                    onClicked: root.moveWanted(row.index, -1)
                }
                GkButton {
                    objectName: root.name + "MoveDown" + row.index
                    text: "↓"; tone: "ghost"; compact: true
                    readonly property string accessibleLabel: t["settings.moveDownNamed"].replace("{name}", row.modelData.id)
                    enabled: row.index < root.rows.length - 1
                    Accessible.name: accessibleLabel
                    onClicked: root.moveWanted(row.index, 1)
                }
                GkButton {
                    objectName: root.name + "Remove" + row.index
                    text: t["settings.remove"]; tone: "ghost"; compact: true
                    readonly property string accessibleLabel: t["settings.removeNamed"].replace("{name}", row.modelData.id)
                    Accessible.name: accessibleLabel
                    onClicked: root.removeWanted(row.index)
                }
            }
        }
    }
}
