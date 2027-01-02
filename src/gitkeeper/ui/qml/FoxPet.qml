import QtQuick
import QtQuick.Controls

Button {
    id: root

    objectName: "foxPetButton"
    implicitWidth: 176
    implicitHeight: 176
    text: ""
    activeFocusOnTab: true
    focusPolicy: Qt.StrongFocus
    padding: 0
    readonly property var t: i18n.strings
    property string accessibleLabel: t["fox.open"]
    property string motionPreference: "reduced"
    Accessible.name: accessibleLabel
    Accessible.description: "A fox's face from the front"
    Accessible.role: Accessible.Button

    Theme { id: theme }

    Rectangle {
        objectName: "reviewWaitingBadge"; property string accessibleLabel: t["reviews.waiting"]
        visible: !!appReviewsViewModel && appReviewsViewModel.review_waiting
        width: 9; height: 9; radius: 4.5
        anchors.right: parent.right; anchors.rightMargin: 16
        anchors.top: parent.top; anchors.topMargin: 16
        color: theme.fail
        border.color: theme.canvas
        border.width: 2
        Accessible.name: accessibleLabel
    }

    background: Rectangle {
        radius: 20
        color: root.down ? "#121215" : root.hovered ? theme.hover : "transparent"
    }

    contentItem: Item {
        FoxMark {
            anchors.centerIn: parent
            width: 144
            height: 144
            detailed: true
        }
    }
}
