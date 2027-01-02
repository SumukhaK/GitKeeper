import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "settings"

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

    component Caption: Label {
        Layout.fillWidth: true; wrapMode: Text.Wrap
        color: theme.muted; font.family: theme.sans; font.pixelSize: theme.fontCaption
    }
    component Field: GkField {
        required property string label  // The text above it, as the name for screen readers.
        Accessible.name: label
    }

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 420)
        spacing: theme.space8

        Label {
            objectName: "setupTitle"; text: t["setup.title"]
            color: theme.text; font.family: theme.sans; font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
        }
        Label {
            objectName: "setupSaved"
            Layout.fillWidth: true; wrapMode: Text.Wrap
            visible: root.setupViewModel?.saved ?? false
            text: t["setup.saved"]
            color: theme.pass; font.family: theme.sans; font.pixelSize: theme.fontBody
            Accessible.name: text
        }
        ColumnLayout {
            objectName: "setupForm"
            visible: !(root.setupViewModel?.saved ?? false)
            spacing: theme.space8
            Caption { objectName: "setupHint"; text: t["setup.hint"]; Layout.bottomMargin: theme.space4 }
            Caption { objectName: "setupOwnerLabel"; text: t["setup.owner"] }
            Field {
                objectName: "setupOwnerInput"; label: t["setup.owner"]; placeholderText: "your-github-name"
                onTextChanged: root.setupViewModel.setField("owner", text)
            }
            Caption { objectName: "setupOwnerHint"; text: t["settings.ownerHint"]; color: theme.dim }
            Caption { objectName: "setupRepositoryLabel"; text: t["setup.repository"] }
            Field {
                objectName: "setupRepositoryInput"; label: t["setup.repository"]
                placeholderText: t["settings.repositoryPlaceholder"]
                onTextChanged: root.setupViewModel.setField("repository", text)
            }
            Caption { objectName: "setupChecksLabel"; text: t["setup.checks"] }
            Field {
                objectName: "setupChecksInput"; label: t["setup.checks"]
                placeholderText: t["settings.checksPlaceholder"]
                enabled: !setupNoChecks.checked
                onTextChanged: root.setupViewModel.setField("checks", text)
            }
            GkCheckBox {
                id: setupNoChecks; objectName: "setupNoChecks"; text: t["setup.noChecks"]
                Layout.fillWidth: true
                property string accessibleLabel: text
                Accessible.name: accessibleLabel
                onToggled: root.setupViewModel.setNoChecks(checked)
            }
            GkButton {
                objectName: "setupSave"; text: t["setup.save"]; tone: "primary"
                property string accessibleLabel: text + ": " + t["setup.saveAccessible"]
                Accessible.name: accessibleLabel
                onClicked: root.setupViewModel.save()
            }
            Caption {
                objectName: "setupError"
                visible: text !== ""
                text: root.setupViewModel?.error ?? ""
                color: theme.fail
            }
        }
    }
}
