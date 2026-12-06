import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root

    objectName: "handscrollPanel"
    width: 820
    height: 500
    radius: 8
    visible: panelVisible
    z: 10
    color: theme.canvas
    border.color: theme.hairline
    border.width: 2
    property bool panelVisible: false
    property var settingsViewModel
    signal closeRequested()

    Theme { id: theme }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 10

        Rectangle {
            Layout.fillWidth: true
            height: 10
            radius: 5
            color: theme.hairline
        }

        RowLayout {
            Layout.fillWidth: true

            Text {
                Layout.fillWidth: true
                text: "GitKeeper - 開発の巻物"
                color: theme.text
                font.pixelSize: 22
                font.weight: Font.DemiBold
            }

            GkButton {
                tone: "ghost"
                objectName: "handscrollCloseButton"
                text: "Close"
                Accessible.name: "Close handscroll"
                onClicked: root.closeRequested()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            GkButton {
                objectName: "reviewsTabButton"; text: "Reviews"; property string accessibleLabel: "Show reviews"
                Accessible.name: accessibleLabel; onClicked: pageStack.currentIndex = 0
            }

            GkButton {
                objectName: "settingsTabButton"
                text: "Settings"
                property string accessibleLabel: "Show settings"
                Accessible.name: accessibleLabel
                onClicked: pageStack.currentIndex = 1
            }
        }

        StackLayout {
            id: pageStack
            objectName: "handscrollPages"
            Layout.fillWidth: true
            Layout.fillHeight: true

            ReviewsPage {
                reviewsViewModel: typeof appReviewsViewModel !== "undefined" ? appReviewsViewModel : null
            }

            SettingsPage {
                settingsViewModel: root.settingsViewModel
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 10
            radius: 5
            color: theme.hairline
        }
    }
}
