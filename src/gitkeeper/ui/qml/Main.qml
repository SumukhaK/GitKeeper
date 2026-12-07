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
    readonly property var t: i18n.strings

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
            text: t["app.tagline"]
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
                            return t["reviews.unavailable"]
                        }
                        var waiting = appReviewsViewModel.items.length
                        if (waiting === 0) {
                            return t["reviews.none"]
                        }
                        return (waiting === 1 ? t["reviews.one"] : t["reviews.many"])
                            .replace("{n}", waiting)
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
            text: t["home.hint"]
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
