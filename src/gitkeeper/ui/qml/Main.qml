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
        spacing: 16

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "GitKeeper"
            color: theme.text
            font.pixelSize: 28
            font.weight: Font.DemiBold
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "Your local PR companion"
            color: theme.muted
            font.pixelSize: 15
        }

        FoxPet {
            Layout.alignment: Qt.AlignHCenter
            motionPreference: window.motionPreference
            onClicked: window.panelVisible = true
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "Select the fox to open the handscroll"
            color: theme.muted
            font.pixelSize: 13
        }
    }

    HandscrollPanel {
        id: handscrollPanel
        anchors.centerIn: parent
        settingsViewModel: appSettingsViewModel
        panelVisible: window.panelVisible
        onCloseRequested: window.panelVisible = false
    }
}
