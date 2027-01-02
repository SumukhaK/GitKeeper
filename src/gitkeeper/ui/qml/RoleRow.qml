import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One job or pull request, drawn from the map the view model builds. It knows nothing else.
// It is one stop for the keyboard and one group for a screen reader, unless it is empty.
Item {
    id: root
    property var job: ({})
    // The card's name, which a screen reader says first.
    property string roleName: ""
    property bool motionEnabled: true
    // Settings' order of repositories, for the seal's colour.
    property var repositories: []
    signal primaryClicked()
    signal secondaryClicked()
    signal queueClicked()

    readonly property string edge: job.edge || "none"
    readonly property string mood: edge !== "none" ? edge
        : ["waiting", "waitingCi", "resting"].includes(job.state) ? "waiting" : "none"
    readonly property bool empty: !job.headline && !job.line
    readonly property string accessibleLabel: empty ? ""
        : [roleName, job.model, job.headline, job.line].filter(Boolean).join(", ")

    implicitHeight: 48
    activeFocusOnTab: !empty
    Accessible.ignored: empty
    Accessible.role: Accessible.Grouping
    Accessible.name: accessibleLabel
    Theme { id: theme }
    // A text that gives way under Kitsune's paws.
    component DipLabel: Label {
        id: dipLabel
        property real kitsuneDip: 0
        textFormat: Text.PlainText
        transform: Translate { y: dipLabel.kitsuneDip }
    }

    Rectangle {
        objectName: "roleRowFocus"
        visible: root.activeFocus
        anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
        color: "transparent"; radius: theme.radiusSmall
        border.width: 2; border.color: theme.ink
    }
    Rectangle {
        objectName: "roleRowBar"
        visible: root.edge === "problem"
        x: 5; width: 3; radius: 1
        anchors.verticalCenter: parent.verticalCenter; height: parent.height - 10
        color: theme.problem
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 16
        visible: !root.empty
        spacing: 13

        StateMark {
            name: "roleCard"
            mood: root.mood; motionEnabled: root.motionEnabled
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            RowLayout {
                spacing: 8
                Seal {
                    objectName: "roleCardSeal"
                    visible: (root.job.number || 0) > 0
                    size: 20; Layout.preferredWidth: 28  // two wide letters, such as WM, at 12 px
                    letters: root.job.seal || ""
                    repository: root.job.repository || ""
                    repositories: root.repositories
                }
                DipLabel {
                    objectName: "roleCardHeadline"
                    Layout.fillWidth: true
                    text: root.job.headline || ""
                    color: root.job.quiet ? theme.ink2 : theme.textStrong
                    font.pixelSize: 15; font.weight: root.job.quiet ? Font.Normal : Font.DemiBold
                    maximumLineCount: 1; elide: Text.ElideRight
                }
            }
            RowLayout {
                spacing: 8
                Rectangle {
                    objectName: "roleCardChip"
                    visible: modelText.text !== ""
                    Layout.fillWidth: true; Layout.maximumWidth: implicitWidth
                    // Room for a model of another engine, such as "glm-5.3 (Sarvam Code)".
                    implicitWidth: Math.min(176, Math.ceil(modelText.implicitWidth) + 17)
                    implicitHeight: modelText.implicitHeight + 2
                    radius: 6
                    color: theme.cardLight
                    ToolTip.visible: chipHover.hovered && modelText.truncated
                    ToolTip.text: modelText.text
                    HoverHandler { id: chipHover }
                    DipLabel {
                        id: modelText
                        objectName: "roleCardModel"
                        anchors.fill: parent
                        anchors.leftMargin: 8; anchors.rightMargin: 8
                        verticalAlignment: Text.AlignVCenter
                        // A name in brackets tells two models apart: its end stays.
                        elide: text.endsWith(")") ? Text.ElideMiddle : Text.ElideRight
                        text: root.job.model || ""
                        color: theme.text; font.family: theme.mono; font.pixelSize: 12
                    }
                }
                DipLabel {
                    objectName: "roleCardLine"
                    Layout.fillWidth: true; Layout.preferredWidth: 0  // the model has room first
                    text: [root.job.modelNote, root.job.line].filter(Boolean).join(" · ")
                    color: theme.muted; font.pixelSize: 13
                    font.underline: opens && (activeFocus || lineHover.hovered)
                    maximumLineCount: 1; elide: Text.ElideRight
                    readonly property bool opens: !!root.job.thenLine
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
        }

        DipLabel {
            objectName: "roleCardTimer"
            visible: text !== ""
            text: root.job.timer || ""
            color: theme.text; font.family: theme.mono; font.pixelSize: 13
        }
        GkButton {
            objectName: "roleCardSecondary"
            visible: text !== ""
            Layout.preferredHeight: 32
            text: root.job.secondary || ""; tone: "secondary"
            Accessible.name: spokenName
            readonly property string spokenName: root.job.state === "blocked"
                ? i18n.strings["reviews.whyBlocked"].replace("{n}", root.job.number)
                : root.job.problem
                ? i18n.strings["details.about"].replace("{what}", root.job.headline) : text
            onClicked: root.secondaryClicked()
        }
        GkButton {
            objectName: "roleCardPrimary"
            visible: text !== ""
            Layout.preferredHeight: 32
            text: root.job.primary || ""; tone: "primary"
            fill: root.edge === "needsYou" || root.edge === "ready" ? theme.needsYou : theme.ink
            Accessible.name: text
            onClicked: root.primaryClicked()
        }
    }
}
