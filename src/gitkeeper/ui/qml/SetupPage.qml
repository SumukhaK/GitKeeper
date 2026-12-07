import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "setupPage"
    property var setupViewModel: null
    visible: !!setupViewModel
    color: theme.canvas
    z: 20
    Theme { id: theme }
    MouseArea { anchors.fill: parent }

    component Field: TextField {
        Layout.fillWidth: true
        color: theme.text; placeholderTextColor: theme.dim; font.pixelSize: 12
        background: Rectangle {
            radius: theme.radiusSmall; color: theme.inset; border.width: 1
            border.color: parent.activeFocus ? theme.accent : theme.hairlineSoft
        }
    }

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 420)
        spacing: 9

        Label { text: "Set up GitKeeper"; color: theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Label { text: "First run: enter your GitHub owner, one repository and its required checks."; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.muted; font.pixelSize: 12 }
        Label { text: "Owner"; color: theme.muted; font.pixelSize: 11 }
        Field {
            objectName: "setupOwnerInput"; placeholderText: "SumukhaK"
            onTextChanged: root.setupViewModel.setField("owner", text)
        }
        Label { text: "Repository URL"; color: theme.muted; font.pixelSize: 11 }
        Field {
            objectName: "setupRepositoryInput"
            placeholderText: "owner/repo or https://github.com/owner/repo"
            onTextChanged: root.setupViewModel.setField("repository", text)
        }
        Label { text: "Required checks (comma separated)"; color: theme.muted; font.pixelSize: 11 }
        Field {
            objectName: "setupChecksInput"; placeholderText: "build, test"
            onTextChanged: root.setupViewModel.setField("checks", text)
        }
        GkButton {
            objectName: "setupSave"; text: "Save and continue"; tone: "primary"; compact: true
            property string accessibleLabel: "Save the first configuration"
            Accessible.name: accessibleLabel
            onClicked: root.setupViewModel.save()
        }
        Label {
            objectName: "setupError"; wrapMode: Text.Wrap; Layout.fillWidth: true
            visible: root.setupViewModel && root.setupViewModel.error !== ""
            text: root.setupViewModel ? root.setupViewModel.error : ""
            color: theme.fail; font.pixelSize: 11
        }
        Label {
            objectName: "setupSaved"; wrapMode: Text.Wrap; Layout.fillWidth: true
            visible: root.setupViewModel && root.setupViewModel.saved
            text: "Saved. Restart GitKeeper to use the new configuration."
            color: theme.pass; font.pixelSize: 11
        }
    }
}
