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

        Label {
            text: "Model ladder (read-only)"
            Accessible.name: text
        }
        TextField {
            id: modelId
            objectName: "settingsModelIdInput"
            Layout.fillWidth: true
            readOnly: true
            text: root.settingsViewModel ? root.settingsViewModel.opencode_model_id : ""
            Accessible.name: "Current model"
        }
        ComboBox {
            id: modelPicker
            objectName: "settingsModelPicker"
            Layout.fillWidth: true
            enabled: false
            model: root.settingsViewModel ? root.settingsViewModel.available_models : []
            currentIndex: root.settingsViewModel
                ? Math.max(0, root.settingsViewModel.available_models.indexOf(root.settingsViewModel.opencode_model_id))
                : -1
            Accessible.name: "OpenCode model ladder (read-only)"
        }
        Text {
            id: modelSuggestion
            objectName: "settingsModelSuggestion"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: root.settingsViewModel && root.settingsViewModel.next_model_suggestion !== ""
                ? "Next in ladder: " + root.settingsViewModel.next_model_suggestion + " (owner confirms)"
                : ""
        }
    }
}
