import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "quotaPanel"
    property var homeViewModel: null
    property bool motionEnabled: true
    readonly property var t: i18n.strings
    readonly property var meters: homeViewModel ? homeViewModel.quotaMeters : []
    readonly property bool hasData: meters.length > 0
    readonly property string error: homeViewModel ? homeViewModel.quotaError : ""
    color: theme.s1; radius: theme.radiusCard
    clip: true
    implicitHeight: column.implicitHeight + 32

    Theme { id: theme }
    component DipText: Text { id: dipText; property real kitsuneDip: 0; transform: Translate { y: dipText.kitsuneDip } }

    function barColor(percent) {
        return percent >= 90 ? theme.fail : percent >= 70 ? theme.waiting : theme.pass
    }

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors { topMargin: 16; bottomMargin: 16; leftMargin: 20; rightMargin: 20 }
        spacing: theme.space8

        RowLayout {
            Layout.fillWidth: true
            Text {
                objectName: "usageHeader"; text: t["usage.header"]; color: theme.ink
                font.family: theme.sans; font.pixelSize: 14; font.weight: Font.DemiBold
                Accessible.name: text
            }
            Item { Layout.fillWidth: true }
            Repeater {
                model: [["usageToday", "today", "usage.today"], ["usageWeek", "week", "usage.week"]]
                delegate: GkButton {
                    required property var modelData
                    objectName: modelData[0]; text: t[modelData[2]]; compact: true
                    tone: root.homeViewModel && root.homeViewModel.usagePeriod === modelData[1]
                        ? "secondary" : "ghost"
                    property string accessibleLabel: t["usage.header"] + ", " + text
                    Accessible.name: accessibleLabel
                    onClicked: root.homeViewModel?.setUsagePeriod(modelData[1])
                }
            }
        }

        // Not a ScrollView: that keeps every turn of the wheel, and Home has to scroll too.
        Flickable {
            id: body
            objectName: "quotaBody"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            // Model rows may scroll here; without any, the message has to be seen whole.
            Layout.preferredHeight: empty.visible ? rows.implicitHeight : 0
            clip: true
            contentHeight: rows.implicitHeight; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            ColumnLayout {
                id: rows
                // A long header can make the body wider than the card's inner space.
                width: Math.min(body.width, column.width)
                spacing: 10

                Rectangle {
                    objectName: "quotaGoCard"
                    visible: root.homeViewModel ? root.homeViewModel.tracksGo : false
                    Layout.fillWidth: true; implicitHeight: goBody.implicitHeight
                    color: "transparent"

                    ColumnLayout {
                        id: goBody
                        anchors.left: parent.left; anchors.right: parent.right
                        anchors.top: parent.top
                        spacing: 10

                        ColumnLayout {
                            objectName: "quotaMeters"; visible: root.hasData
                            Layout.fillWidth: true; spacing: 8
                            Repeater {
                                model: root.meters
                                delegate: Item {
                                    objectName: "quotaMeter" + index
                                    Layout.fillWidth: true; implicitHeight: meterBody.implicitHeight
                                    property string accessibleLabel: modelData.label + ", " + modelData.percent
                                        + ", " + modelData.reset
                                    Accessible.name: accessibleLabel
                                    ColumnLayout {
                                        id: meterBody
                                        anchors.left: parent.left; anchors.right: parent.right; spacing: 3
                                        GridLayout {
                                            Layout.fillWidth: true; rowSpacing: 0
                                            // The reset goes below when both don't fit in one line.
                                            columns: label.implicitWidth + columnSpacing + value.implicitWidth
                                                <= meterBody.width ? 2 : 1
                                            Text {
                                                id: label
                                                objectName: "quotaLabel" + index
                                                text: (index ? "" : "OpenCode Go, ") + modelData.label
                                                color: theme.ink2; font.family: theme.sans
                                                font.pixelSize: 13; font.capitalization: Font.Capitalize
                                            }
                                            Text {
                                                id: value
                                                objectName: "quotaValue" + index
                                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                                horizontalAlignment: parent.columns > 1 ? Text.AlignRight : Text.AlignLeft
                                                text: modelData.percent + " · " + modelData.reset
                                                color: theme.ink2; font.family: theme.sans
                                                font.pixelSize: 12
                                            }
                                        }
                                        Rectangle {
                                            Layout.fillWidth: true; height: 4; radius: 2; color: theme.s3
                                            Rectangle {
                                                width: parent.width * modelData.bar / 100; height: parent.height
                                                radius: 2; color: root.barColor(modelData.bar)
                                                Behavior on width {
                                                    enabled: root.motionEnabled
                                                    NumberAnimation { duration: 160 }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        Text {
                            objectName: "quotaError"; visible: root.error !== ""; Layout.fillWidth: true
                            wrapMode: Text.Wrap; text: root.error; color: theme.fail
                            font.family: theme.sans; font.pixelSize: 12; Accessible.name: text
                        }
                        Text {
                            objectName: "quotaStale"; visible: root.homeViewModel && root.homeViewModel.quotaStale
                            Layout.fillWidth: true; wrapMode: Text.Wrap; text: t["quota.stale"]
                            color: theme.waiting; font.family: theme.sans; font.pixelSize: 12
                            Accessible.name: text
                        }
                    }
                }

                Repeater {
                    model: root.homeViewModel ? root.homeViewModel.usageRows : []
                    delegate: ColumnLayout {
                        required property var modelData
                        required property int index
                        objectName: "usageRow" + index
                        Layout.fillWidth: true; spacing: 2
                        property string accessibleLabel: [modelData.model, modelData.runs, modelData.limited,
                            modelData.tokens, modelData.cost, modelData.resting].filter(Boolean).join(", ")
                        Accessible.name: accessibleLabel
                        RowLayout {
                            DipText {
                                Layout.fillWidth: true; text: modelData.model; elide: Text.ElideRight
                                color: theme.ink2; font.family: theme.sans; font.pixelSize: 13
                            }
                            Text {
                                objectName: "usageValue" + index
                                text: modelData.runs + " · " + modelData.cost
                                color: theme.ink; font.family: theme.sans; font.pixelSize: 13
                            }
                            HoverHandler { id: rowHover }
                            ToolTip.visible: rowHover.hovered
                            ToolTip.text: [modelData.tokens, modelData.limited, modelData.cached]
                                .filter(Boolean).join(" · ")
                        }
                        Text {
                            visible: text !== ""; text: modelData.resting
                            color: theme.waiting; font.family: theme.sans; font.pixelSize: 12
                        }
                    }
                }
                RowLayout {
                    id: empty
                    objectName: "usageEmpty"
                    readonly property bool today: root.homeViewModel?.usagePeriod === "today"
                    visible: root.homeViewModel?.usageRows.length === 0
                    Layout.fillWidth: true; spacing: theme.space12
                    Text {
                        objectName: "usageEmptyText"
                        Layout.fillWidth: true; wrapMode: Text.Wrap
                        text: t["usage.none"]; color: theme.ink2; font.family: theme.sans; font.pixelSize: 13
                    }
                    GkButton {
                        objectName: "usageOther"; compact: true
                        text: parent.today ? t["usage.week"] : t["usage.today"]
                        onClicked: root.homeViewModel.setUsagePeriod(parent.today ? "week" : "today")
                    }
                }
            }
        }

        Text {
            objectName: "usageNote"; text: t["usage.note"]; Layout.fillWidth: true
            wrapMode: Text.Wrap; color: theme.dim; font.family: theme.sans
            font.pixelSize: 12; Accessible.name: text
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                objectName: "quotaUpdated"; color: theme.dim
                Layout.fillWidth: true; elide: Text.ElideRight
                font.family: theme.sans; font.pixelSize: 12
                text: root.homeViewModel?.quotaUpdated
                    ? [t["quota.updated"].replace("{time}", root.homeViewModel.quotaUpdated),
                        root.homeViewModel.quotaSource].filter(Boolean).join(" · ") : ""
                Accessible.name: text
            }
            GkButton {
                objectName: "quotaRefresh"; text: t["quota.refresh"]; tone: "ghost"
                compact: true
                property string accessibleLabel: t["quota.refresh"] + " " + t["quota.header"]
                Accessible.name: accessibleLabel
                onClicked: root.homeViewModel?.refreshQuota()
            }
        }
    }
}

