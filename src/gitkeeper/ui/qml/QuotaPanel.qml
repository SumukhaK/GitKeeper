import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "quotaPanel"
    property var homeViewModel: null
    property bool motionEnabled: true
    property bool stacked: false
    readonly property var t: i18n.strings
    readonly property var meters: homeViewModel ? homeViewModel.quotaMeters : []
    readonly property bool hasData: meters.length > 0
    readonly property string error: homeViewModel ? homeViewModel.quotaError : ""
    color: theme.surface; radius: theme.radius; border.color: theme.hairline
    implicitHeight: 250
    clip: true

    Theme { id: theme }

    function barColor(percent) {
        return percent >= 90 ? theme.fail : percent >= 70 ? theme.accent : theme.pass
    }

    Component {
        id: modelRow
        ColumnLayout {
            Layout.fillWidth: true; spacing: 3
            property string accessibleLabel: modelData.model + ", " + modelData.value
            Accessible.name: accessibleLabel
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true; text: modelData.model; elide: Text.ElideRight
                    color: theme.muted; font.family: theme.mono; font.pixelSize: 11
                }
                Text {
                    objectName: "quota" + modelData.role + "Value" + index
                    text: modelData.value; color: theme.text
                    font.family: theme.mono; font.pixelSize: 11
                }
            }
            Rectangle {
                Layout.fillWidth: true; height: 3; color: theme.inset
                Rectangle {
                    width: parent.width * modelData.bar / 100; height: parent.height
                    color: root.barColor(modelData.bar)
                    Behavior on width {
                        enabled: root.motionEnabled
                        NumberAnimation { duration: 160 }
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Rectangle { width: 6; height: 6; radius: 3; color: theme.pass }
            Text {
                objectName: "usageHeader"; text: t["usage.header"]; color: theme.text
                font.family: theme.mono; font.pixelSize: 11; font.letterSpacing: 1.0
                font.capitalization: Font.AllUppercase; Accessible.name: text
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

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 1
            color: theme.hairline
        }

        ScrollView {
            id: body
            objectName: "quotaBody"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            contentWidth: availableWidth
            background: null
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical.policy: ScrollBar.AsNeeded

            ColumnLayout {
                width: body.availableWidth
                spacing: 10

                Repeater {
                    model: root.homeViewModel ? root.homeViewModel.usageRows : []
                    delegate: ColumnLayout {
                        required property var modelData
                        required property int index
                        objectName: "usageRow" + index
                        Layout.fillWidth: true; spacing: 2
                        property string accessibleLabel: [modelData.model, modelData.runs,
                            modelData.tokens, modelData.cost, modelData.resting]
                            .filter(part => part !== "").join(", ")
                        Accessible.name: accessibleLabel
                        Text {
                            Layout.fillWidth: true; text: modelData.model; elide: Text.ElideRight
                            color: theme.muted; font.family: theme.mono; font.pixelSize: 11
                        }
                        Text {
                            Layout.fillWidth: true; wrapMode: Text.Wrap
                            text: [modelData.runs, modelData.tokens, modelData.cost,
                                modelData.resting].filter(part => part !== "").join(" · ")
                            color: theme.text; font.family: theme.mono; font.pixelSize: 11
                            HoverHandler { id: tokensHover }
                            ToolTip.visible: tokensHover.hovered
                            ToolTip.text: modelData.cached
                        }
                    }
                }
                Text {
                    objectName: "usageNote"; text: t["usage.note"]; Layout.fillWidth: true
                    wrapMode: Text.Wrap; color: theme.dim; font.family: theme.mono
                    font.pixelSize: 10; Accessible.name: text
                }

                Rectangle {
                    objectName: "quotaGoCard"
                    visible: root.homeViewModel ? root.homeViewModel.tracksGo : false
                    Layout.fillWidth: true; implicitHeight: goBody.implicitHeight + 20
                    color: "transparent"; radius: theme.radius; border.color: theme.hairline

                    ColumnLayout {
                        id: goBody
                        anchors.left: parent.left; anchors.right: parent.right
                        anchors.top: parent.top; anchors.margins: 10
                        spacing: 10

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                objectName: "quotaHeader"; text: t["quota.header"]
                                color: theme.text; font.family: theme.mono; font.pixelSize: 11
                                font.letterSpacing: 1.0; font.capitalization: Font.AllUppercase
                                Accessible.name: text
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                objectName: "quotaSource"; visible: text !== ""
                                text: root.homeViewModel ? root.homeViewModel.quotaSource : ""
                                color: theme.dim; font.family: theme.mono; font.pixelSize: 11
                            }
                        }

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
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Text {
                                                text: modelData.label; color: theme.muted
                                                font.family: theme.mono; font.pixelSize: 11
                                                font.capitalization: Font.AllUppercase
                                            }
                                            Item { Layout.fillWidth: true }
                                            Text {
                                                text: modelData.percent; color: theme.text
                                                font.family: theme.mono; font.pixelSize: 11
                                            }
                                        }
                                        Rectangle {
                                            Layout.fillWidth: true; height: 4; radius: 2; color: theme.inset
                                            Rectangle {
                                                width: parent.width * modelData.bar / 100; height: parent.height
                                                radius: 2; color: root.barColor(modelData.bar)
                                                Behavior on width {
                                                    enabled: root.motionEnabled
                                                    NumberAnimation { duration: 160 }
                                                }
                                            }
                                        }
                                        Text {
                                            text: modelData.reset; color: theme.dim
                                            font.family: theme.mono; font.pixelSize: 10
                                        }
                                    }
                                }
                            }
                        }

                        Text {
                            objectName: "quotaReviewerLabel"; text: t["quota.reviewer"]; color: theme.mutedSoft
                            font.family: theme.mono; font.pixelSize: 10; font.capitalization: Font.AllUppercase
                        }
                        Repeater {
                            model: root.homeViewModel ? root.homeViewModel.quotaReviewRows : []
                            delegate: modelRow
                        }
                        Text {
                            objectName: "quotaWorkersLabel"; text: t["quota.workers"]; color: theme.mutedSoft
                            font.family: theme.mono; font.pixelSize: 10; font.capitalization: Font.AllUppercase
                        }
                        Repeater {
                            model: root.homeViewModel ? root.homeViewModel.quotaWorkerRows : []
                            delegate: modelRow
                        }

                        Text {
                            objectName: "quotaError"; visible: root.error !== ""; Layout.fillWidth: true
                            wrapMode: Text.Wrap; text: root.error; color: theme.fail
                            font.family: theme.mono; font.pixelSize: 11; Accessible.name: text
                        }
                        Text {
                            objectName: "quotaStale"; visible: root.homeViewModel && root.homeViewModel.quotaStale
                            Layout.fillWidth: true; wrapMode: Text.Wrap; text: t["quota.stale"]
                            color: theme.accent; font.family: theme.mono; font.pixelSize: 10
                            Accessible.name: text
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 1
            color: theme.hairline
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                objectName: "quotaUpdated"; color: theme.dim
                font.family: theme.mono; font.pixelSize: 10
                text: root.homeViewModel && root.homeViewModel.quotaUpdated
                    ? t["quota.updated"].replace("{time}", root.homeViewModel.quotaUpdated) : ""
                Accessible.name: text
            }
            Item { Layout.fillWidth: true }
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

