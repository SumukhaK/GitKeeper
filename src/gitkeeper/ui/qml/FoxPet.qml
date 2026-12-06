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
    property string accessibleLabel: "Open GitKeeper handscroll"
    property string motionPreference: "reduced"
    Accessible.name: accessibleLabel
    Accessible.description: "Original nine-tailed fox-spirit companion"
    Accessible.role: Accessible.Button

    Theme { id: theme }

    Rectangle {
        objectName: "reviewWaitingBadge"; property string accessibleLabel: "Review waiting"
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
        Repeater {
            model: 9

            delegate: Rectangle {
                required property int index
                width: 6.5
                height: 48
                radius: width / 2
                x: parent.width / 2 - width / 2
                y: 30
                rotation: (index - 4) * 11
                transformOrigin: Item.Bottom
                opacity: 0.92
                color: index % 2 === 0 ? "#E85A1F" : theme.accent
            }
        }

        Rectangle {
            id: face
            width: 52
            height: 48
            radius: 21
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 6
            color: "#F5EFE6"

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 17
                spacing: 16

                Rectangle {
                    width: 4
                    height: 5
                    radius: 2
                    color: "#14141A"
                }

                Rectangle {
                    width: 4
                    height: 5
                    radius: 2
                    color: "#14141A"
                }
            }

            Rectangle {
                width: 7
                height: 5
                radius: 2
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 10
                color: theme.accent
            }
        }

        Rectangle {
            width: 13
            height: 19
            radius: 4
            x: face.x - 5
            y: face.y - 9
            rotation: -14
            color: theme.accent
            border.color: theme.canvas
            border.width: 2
        }

        Rectangle {
            width: 13
            height: 19
            radius: 4
            x: face.x + face.width - 8
            y: face.y - 9
            rotation: 14
            color: theme.accent
            border.color: theme.canvas
            border.width: 2
        }
    }
}
