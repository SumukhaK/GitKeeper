import QtQuick
import QtQuick.Controls

Button {
    id: root

    objectName: "foxPetButton"
    implicitWidth: 104
    implicitHeight: 104
    text: ""
    activeFocusOnTab: true
    focusPolicy: Qt.StrongFocus
    padding: 0
    readonly property var t: i18n.strings
    property string accessibleLabel: t["fox.open"]
    property string motionPreference: "reduced"
    Accessible.name: accessibleLabel
    Accessible.description: "Abstract fox mark"
    Accessible.role: Accessible.Button

    Theme { id: theme }

    Rectangle {
        objectName: "reviewWaitingBadge"; property string accessibleLabel: t["reviews.waiting"]
        visible: !!appReviewsViewModel && appReviewsViewModel.review_waiting
        width: 9; height: 9; radius: 4.5
        anchors.right: parent.right; anchors.rightMargin: 15
        anchors.top: parent.top; anchors.topMargin: 15
        color: theme.fail
        border.color: theme.canvas
        border.width: 2
        Accessible.name: accessibleLabel
    }

    background: Rectangle {
        radius: 14
        color: root.down ? "#121215" : root.hovered ? theme.hover : "transparent"
    }

    contentItem: Item {
        FoxMark {
            anchors.centerIn: parent
            width: 84
            height: 84
            ground: root.down || root.hovered ? theme.hover : theme.canvas
        }
    }
}
