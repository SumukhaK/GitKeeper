import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// What happened, who did it and when; the newest line is last.
Rectangle {
    id: root
    property var homeViewModel: null
    signal problemWanted(int id)
    signal diagnosticsWanted()
    signal queueRequested()
    readonly property var t: i18n.strings
    readonly property var names: ({ builder: t["home.builder"], reviewer: t["home.reviewer"], ci: "CI" })
    readonly property var tones: ({ OK: theme.pass, WARN: theme.waiting, ERROR: theme.problem })
    color: theme.s1; radius: theme.radiusCard

    Theme { id: theme }
    component DipLabel: Label { id: dipLabel; property real kitsuneDip: 0; transform: Translate { y: dipLabel.kitsuneDip } }

    ColumnLayout {
        anchors { fill: parent; topMargin: 16; bottomMargin: 16; leftMargin: 20; rightMargin: 20 }
        spacing: theme.space8

        RowLayout {
            DipLabel {
                objectName: "homeActivityTitle"
                Layout.fillWidth: true
                text: t["home.activity"]; color: theme.ink
                font.family: theme.sans; font.pixelSize: 14; font.weight: Font.DemiBold
            }
            GkButton {
                objectName: "homeDiagnostics"; tone: "ghost"; compact: true
                text: t["diagnostics.all"]
                onClicked: root.diagnosticsWanted()
            }
            GkButton {
                objectName: "homeAutoFollow"; tone: "ghost"; compact: true
                text: root.homeViewModel?.autoFollow ? t["home.autoFollowOn"] : t["home.autoFollowOff"]
                onClicked: root.homeViewModel.setAutoFollow(!root.homeViewModel.autoFollow)
            }
        }

        ListView {
            id: activity
            objectName: "homeActivity"
            property string accessibleLabel: t["home.activityLog"]
            Accessible.name: accessibleLabel
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; spacing: theme.space8
            model: root.homeViewModel ? root.homeViewModel.activity : []
            onCountChanged: if (root.homeViewModel?.autoFollow) positionViewAtEnd()
            delegate: RowLayout {
                required property var modelData
                required property int index
                objectName: "homeActivityRow" + index
                readonly property var texts: [modelData.time, root.names[modelData.who] ?? "GitKeeper",
                    modelData.message]
                width: activity.width; spacing: theme.space12
                Accessible.role: Accessible.ListItem
                Accessible.name: texts.join(" · ")
                DipLabel {
                    Layout.alignment: Qt.AlignTop
                    text: texts[0]; color: theme.ink3; font.family: theme.mono; font.pixelSize: 12
                }
                DipLabel {
                    Layout.alignment: Qt.AlignTop; Layout.preferredWidth: 80
                    text: texts[1]; elide: Text.ElideRight
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: 12
                }
                DipLabel {
                    Layout.alignment: Qt.AlignTop; Layout.fillWidth: true
                    text: texts[2]; textFormat: Text.PlainText; wrapMode: Text.Wrap
                    color: root.tones[modelData.level]
                        ?? (index === activity.count - 1 ? theme.ink : theme.ink2)
                    font.family: theme.sans; font.pixelSize: 13
                }
                GkButton {
                    objectName: "homeActivityDetails"
                    Layout.topMargin: -theme.space8; Layout.bottomMargin: -theme.space8
                    Layout.alignment: Qt.AlignTop
                    visible: modelData.problem > 0
                    text: t["details.show"]; tone: "ghost"; compact: true
                    Accessible.name: t["details.about"].replace("{what}", modelData.message)
                    onClicked: root.problemWanted(modelData.problem)
                }
            }

            Column {
                objectName: "homeActivityEmpty"
                anchors.centerIn: parent
                visible: activity.count === 0
                spacing: theme.space8
                DipLabel {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: t["home.noActivity"]; color: theme.ink2
                    font.family: theme.sans; font.pixelSize: 13
                }
                GkButton {
                    objectName: "homeActivityQueue"
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: t["home.openQueue"]; compact: true
                    onClicked: root.queueRequested()
                }
            }
        }
    }
}
