import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window

    objectName: "companionWindow"
    width: 900
    height: 620
    minimumWidth: 720
    minimumHeight: 500
    visible: true
    title: "GitKeeper"
    color: theme.canvas
    property bool panelVisible: false
    property string motionPreference: "reduced"

    Theme { id: theme }

    ColumnLayout {
        anchors.centerIn: parent
        spacing: 0

        FoxPet {
            Layout.alignment: Qt.AlignHCenter
            motionPreference: window.motionPreference
            onClicked: window.panelVisible = true
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 24
            text: "gitkeeper"
            color: theme.text
            font.family: theme.mono
            font.pixelSize: 23
            font.letterSpacing: 5
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 10
            text: "Your local PR companion"
            color: theme.muted
            font.pixelSize: 13
        }

        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 30
            implicitWidth: statusPill.width + 30
            implicitHeight: 30
            radius: 15
            color: theme.surface
            border.color: theme.hairline
            border.width: 1

            Row {
                id: statusPill
                anchors.centerIn: parent
                spacing: 9

                Rectangle {
                    width: 6
                    height: 6
                    radius: 3
                    anchors.verticalCenter: parent.verticalCenter
                    color: theme.pass
                }

                Text {
                    objectName: "idleStatusText"
                    text: {
                        if (typeof appReviewsViewModel === "undefined" || !appReviewsViewModel) {
                            return "reviews unavailable"
                        }
                        var waiting = appReviewsViewModel.items.length
                        if (waiting === 0) {
                            return "no reviews waiting"
                        }
                        return waiting + (waiting === 1 ? " review waiting" : " reviews waiting")
                    }
                    color: theme.muted
                    font.family: theme.mono
                    font.pixelSize: 11
                    Accessible.name: text
                }
            }
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 16
            text: "Click the fox to open the panel"
            color: theme.dim
            font.pixelSize: 12
        }
    }

    HandscrollPanel {
        id: handscrollPanel
        settingsViewModel: appSettingsViewModel
        panelVisible: window.panelVisible
        onCloseRequested: window.panelVisible = false
    }

    SetupPage {
        anchors.fill: parent
        setupViewModel: typeof appSetupViewModel !== "undefined" ? appSetupViewModel : null
    }
}
