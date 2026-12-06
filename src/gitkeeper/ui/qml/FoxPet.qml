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
    property string accessibleLabel: "Open GitKeeper handscroll"
    property string motionPreference: "reduced"
    Accessible.name: accessibleLabel
    Accessible.description: "Original nine-tailed fox-spirit companion"
    Accessible.role: Accessible.Button

    Theme { id: theme }

    Rectangle {
        objectName: "reviewWaitingBadge"; property string accessibleLabel: "Review waiting"
        visible: !!appReviewsViewModel && appReviewsViewModel.review_waiting
        width: 14; height: 14; radius: 7; anchors.right: parent.right; anchors.top: parent.top
        color: theme.fail; Accessible.name: accessibleLabel
    }

    background: Rectangle {
        radius: 12
        color: root.down ? theme.hover : theme.canvas
        border.color: theme.hairline
        border.width: 1
    }

    contentItem: Item {
        Repeater {
            model: 9

            delegate: Rectangle {
                required property int index
                width: 9
                height: 38
                radius: width / 2
                x: parent.width / 2 - width / 2 + (index - 4) * 6
                y: 10 + Math.abs(index - 4)
                rotation: (index - 4) * 7
                transformOrigin: Item.Bottom
                color: index % 2 === 0 ? "#E85A1F" : theme.accent
                border.color: theme.canvas
                border.width: 1
            }
        }

        Rectangle {
            width: 44
            height: 38
            radius: 18
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 15
            color: "#f7e8ce"
            border.color: theme.canvas
            border.width: 1

            Rectangle {
                width: 9
                height: 16
                radius: 3
                x: 2
                y: -7
                rotation: -24
                color: theme.accent
            }

            Rectangle {
                width: 9
                height: 16
                radius: 3
                anchors.right: parent.right
                anchors.rightMargin: 2
                y: -7
                rotation: 24
                color: theme.accent
            }

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 13
                spacing: 15

                Rectangle {
                    width: 4
                    height: 5
                    radius: 2
                    color: theme.canvas
                }

                Rectangle {
                    width: 4
                    height: 5
                    radius: 2
                    color: theme.canvas
                }
            }

            Rectangle {
                width: 5
                height: 4
                radius: 2
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 8
                color: theme.accent
            }
        }
    }
}
