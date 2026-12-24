import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One Home card, drawn from the map the view model builds. It decides nothing itself.
Item {
    id: root
    property var card: ({})
    property string roleName: ""
    property bool motionEnabled: true
    // Settings' order of repositories, for the seal's colour.
    property var repositories: []
    signal primaryClicked()
    signal secondaryClicked()
    signal queueClicked()

    readonly property string edge: card.edge || "none"
    readonly property bool working: edge === "working"
    readonly property color edgeColor: working ? Qt.alpha(theme.pass, 0.45)
        : edge === "needsYou" ? theme.accent
        : edge === "problem" ? theme.fail : theme.hairline
    readonly property string accessibleLabel:
        [roleName, card.model, card.headline, card.line].filter(Boolean).join(", ")

    implicitHeight: Math.max(90, row.implicitHeight + 22)
    activeFocusOnTab: true
    Accessible.role: Accessible.Grouping
    Accessible.name: accessibleLabel
    Theme { id: theme }

    Rectangle {
        objectName: "roleCardEdge"
        anchors.fill: parent
        radius: 12
        color: theme.surface
        border.width: root.activeFocus ? 2 : 1
        border.color: root.edgeColor
    }

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 16
        anchors.topMargin: 11; anchors.bottomMargin: 11
        spacing: 13

        Item {
            implicitWidth: 18; implicitHeight: 18
            Rectangle {
                objectName: "roleCardDot"
                anchors.fill: parent
                visible: !root.working
                radius: 9
                color: root.edge === "none" ? theme.muted : root.edgeColor
            }
            Canvas {
                objectName: "roleCardRing"
                anchors.fill: parent
                visible: root.working
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    ctx.lineWidth = 2
                    ctx.strokeStyle = theme.buttonLine
                    ctx.beginPath(); ctx.arc(9, 9, 8, 0, 2 * Math.PI); ctx.stroke()
                    ctx.strokeStyle = theme.pass
                    ctx.beginPath(); ctx.arc(9, 9, 8, -Math.PI / 2, 0); ctx.stroke()
                }
                RotationAnimation on rotation {
                    objectName: "roleCardSpin"
                    running: root.working && root.motionEnabled && root.visible
                    from: 0; to: 360; duration: 1100; loops: Animation.Infinite
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3
            RowLayout {
                spacing: 8
                Label { text: root.roleName; color: theme.muted; font.pixelSize: 13 }
                Rectangle {
                    objectName: "roleCardChip"
                    visible: modelText.text !== ""
                    Layout.fillWidth: true
                    Layout.maximumWidth: implicitWidth
                    implicitWidth: Math.ceil(modelText.implicitWidth) + 17
                    implicitHeight: modelText.implicitHeight + 2
                    radius: 6
                    color: theme.raised
                    Label {
                        id: modelText
                        objectName: "roleCardModel"
                        anchors.fill: parent
                        anchors.leftMargin: 8; anchors.rightMargin: 8
                        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                        text: root.card.model || ""
                        color: theme.text; font.family: theme.mono; font.pixelSize: 12
                    }
                }
                Label {
                    objectName: "roleCardNote"
                    Layout.fillWidth: true
                    text: root.card.modelNote || ""
                    color: theme.muted; font.pixelSize: 12; elide: Text.ElideRight
                }
            }
            RowLayout {
                spacing: 8
                Seal {
                    objectName: "roleCardSeal"
                    visible: (root.card.number || 0) > 0
                    letters: root.card.seal || ""
                    repository: root.card.repository || ""
                    repositories: root.repositories
                }
                Label {
                    objectName: "roleCardHeadline"
                    Layout.fillWidth: true
                    text: root.card.headline || ""
                    textFormat: Text.PlainText
                    color: theme.textStrong; font.pixelSize: 15; font.weight: Font.DemiBold
                    maximumLineCount: 1; elide: Text.ElideRight
                }
            }
            Label {
                objectName: "roleCardLine"
                Layout.fillWidth: true
                text: root.card.line || ""
                textFormat: Text.PlainText
                color: theme.muted; font.pixelSize: 13
                font.underline: opens && (activeFocus || lineHover.hovered)
                maximumLineCount: 1; elide: Text.ElideRight
                readonly property bool opens: !!root.card.thenLine
                activeFocusOnTab: opens
                Accessible.role: opens ? Accessible.Link : Accessible.StaticText
                Accessible.name: text
                Accessible.onPressAction: if (opens) root.queueClicked()
                Keys.enabled: opens
                Keys.onReturnPressed: root.queueClicked()
                Keys.onEnterPressed: root.queueClicked()
                HoverHandler {
                    id: lineHover
                    enabled: parent.opens; cursorShape: Qt.PointingHandCursor
                }
                TapHandler { enabled: parent.opens; onTapped: root.queueClicked() }
            }
        }

        Label {
            objectName: "roleCardTimer"
            visible: text !== ""
            text: root.card.timer || ""
            color: theme.text; font.family: theme.mono; font.pixelSize: 13
        }
        GridLayout {
            Layout.fillWidth: false
            visible: !!(root.card.primary || root.card.secondary || root.card.queue)
            // Three buttons on a narrow card: the first one gets its own row.
            readonly property bool full: !!root.card.primary && !!root.card.secondary && !!root.card.queue
            readonly property bool narrow: root.width < 560
            columns: !narrow ? 3 : full ? 2 : 1
            columnSpacing: 13; rowSpacing: 4
            GkButton {
                objectName: "roleCardPrimary"
                visible: text !== ""
                Layout.columnSpan: parent.narrow && parent.full ? 2 : 1
                Layout.alignment: Qt.AlignRight
                Layout.preferredHeight: 32
                text: root.card.primary || ""; tone: "primary"
                Accessible.name: text
                onClicked: root.primaryClicked()
            }
            GkButton {
                objectName: "roleCardSecondary"
                visible: text !== ""
                Layout.alignment: Qt.AlignRight
                Layout.preferredHeight: 32
                text: root.card.secondary || ""; tone: "secondary"
                Accessible.name: spokenName
                readonly property string spokenName: root.card.state === "blocked"
                    ? i18n.strings["reviews.whyBlocked"].replace("{n}", root.card.number)
                    : root.card.problem
                    ? i18n.strings["details.about"].replace("{what}", root.card.headline) : text
                onClicked: root.secondaryClicked()
            }
            GkButton {
                objectName: "roleCardQueue"
                visible: text !== ""
                Layout.alignment: Qt.AlignRight
                Layout.preferredHeight: 32
                text: root.card.queue || ""; tone: "secondary"
                Accessible.name: text
                onClicked: root.queueClicked()
            }
        }
    }
}
