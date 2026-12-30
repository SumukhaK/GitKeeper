import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "setupPage"
    property var setupViewModel: null
    readonly property var t: i18n.strings
    visible: !!setupViewModel
    color: theme.canvas
    z: 20
    Theme { id: theme }
    MouseArea { anchors.fill: parent }

    component Field: TextField {
        required property string label  // The text above it, as the name for screen readers.
        Accessible.name: label
        Layout.fillWidth: true
        color: theme.text; placeholderTextColor: theme.dim; font.pixelSize: 12
        background: Rectangle { radius: theme.radiusSmall; color: theme.inset; border.width: 1
            border.color: parent.activeFocus ? theme.accent : theme.hairlineSoft }
    }

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 420)
        spacing: 9

        Label { objectName: "setupTitle"; text: t["setup.title"]; color: theme.text
            font.pixelSize: 20; font.weight: Font.DemiBold }
        Label { objectName: "setupHint"; text: t["setup.hint"]; wrapMode: Text.Wrap
            Layout.fillWidth: true; color: theme.muted; font.pixelSize: 12 }
        Label { objectName: "setupOwnerLabel"; text: t["setup.owner"]; color: theme.muted
            font.pixelSize: 11 }
        Field {
            objectName: "setupOwnerInput"; label: t["setup.owner"]; placeholderText: "SumukhaK"
            onTextChanged: root.setupViewModel.setField("owner", text)
        }
        Label { objectName: "setupOwnerHint"; text: t["settings.ownerHint"]; wrapMode: Text.Wrap
            Layout.fillWidth: true; color: theme.dim; font.pixelSize: 10 }
        Label { objectName: "setupRepositoryLabel"; text: t["setup.repository"]; color: theme.muted
            font.pixelSize: 11 }
        Field {
            objectName: "setupRepositoryInput"; label: t["setup.repository"]
            placeholderText: t["settings.repositoryPlaceholder"]
            onTextChanged: root.setupViewModel.setField("repository", text)
        }
        Label { objectName: "setupChecksLabel"; text: t["setup.checks"]; wrapMode: Text.Wrap
            Layout.fillWidth: true; color: theme.muted; font.pixelSize: 11 }
        Field {
            objectName: "setupChecksInput"; label: t["setup.checks"]
            placeholderText: t["settings.checksPlaceholder"]
            enabled: !setupNoChecks.checked
            onTextChanged: root.setupViewModel.setField("checks", text)
        }
        CheckBox {
            id: setupNoChecks; objectName: "setupNoChecks"; text: t["setup.noChecks"]
            palette { windowText: theme.muted; base: theme.inset; text: theme.accent; mid: theme.dim }
            property string accessibleLabel: text
            Accessible.name: accessibleLabel
            onToggled: root.setupViewModel.setNoChecks(checked)
        }
        GkButton {
            objectName: "setupSave"; text: t["setup.save"]; tone: "primary"; compact: true
            property string accessibleLabel: text + ": " + t["setup.saveAccessible"]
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
            text: t["setup.saved"]
            color: theme.pass; font.pixelSize: 11
        }
    }
}
