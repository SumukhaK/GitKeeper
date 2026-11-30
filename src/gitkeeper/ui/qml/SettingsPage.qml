import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var settingsViewModel: null

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        Label {
            text: "Motion preference"
            Accessible.name: text
        }
        ComboBox {
            id: motionPreference
            objectName: "settingsMotionPreference"
            Layout.fillWidth: true
            model: ["system", "reduced", "disabled"]
            Accessible.name: "Motion preference"
            onActivated: root.settingsViewModel.set_motion_preference(currentText)
        }
    }
}
