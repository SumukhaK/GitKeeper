import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// The repositories GitKeeper watches, one row each, and the form that adds or edits one.
Rectangle {
    id: root
    property var settingsViewModel: null
    property bool formOpen: false
    // The repository that the form edits; empty while it adds one.
    property string editing: ""
    readonly property var t: i18n.strings
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: t["settings.repositories"]
    Theme { id: theme }

    component Small: Label {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
        Accessible.name: text
    }

    function checksLine(repository) {
        const line = repository.required === 0 ? t["settings.checksNone"]
            : repository.required === 1 ? t["settings.checksOne"]
            : t["settings.checksMany"].replace("{n}", repository.required)
        return repository.postsReview ? line + " · " + t["settings.postsReview"] : line
    }

    function openForm(name, checks) {
        editing = name
        checksInput.text = checks
        noChecks.checked = name !== "" && checks === ""
        settingsViewModel.setNoChecks(noChecks.checked)
        settingsViewModel.forgetRepositoryError()
        formOpen = true
        if (name === "") nameInput.forceActiveFocus()
        else checksInput.forceActiveFocus()
    }

    function closeForm() {
        formOpen = false
        nameInput.text = ""
    }

    Connections {
        target: root.settingsViewModel
        function onRepositories_saved() { root.closeForm() }
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space12
        RowLayout {
            Label {
                Layout.fillWidth: true
                text: t["settings.repositories"]; elide: Text.ElideRight
                color: theme.ink; font.family: theme.sans
                font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading; Accessible.name: text
            }
            GkButton {
                objectName: "settingsRepositoryAdd"
                text: t["settings.addRepository"]
                onClicked: root.openForm("", "")
            }
        }
        Small {
            objectName: "settingsRepositoryWatchedNote"
            visible: !(root.settingsViewModel?.repositoriesPending ?? false)
            text: t["settings.repositoriesNote"]
        }
        Repeater {
            model: root.settingsViewModel?.repositories ?? []
            delegate: RowLayout {
                id: row
                required property var modelData
                required property int index
                spacing: theme.space12
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.name + ", " + checks.text
                Seal { letters: row.modelData.seal; place: row.index; size: 24 }
                ColumnLayout {
                    spacing: 2
                    Label {
                        objectName: "settingsRepositoryName" + row.index
                        Layout.fillWidth: true; elide: Text.ElideMiddle
                        text: row.modelData.name; textFormat: Text.PlainText
                        color: theme.ink; font.family: theme.mono; font.pixelSize: theme.fontBody
                    }
                    Small {
                        id: checks
                        objectName: "settingsRepositoryChecks" + row.index
                        text: root.checksLine(row.modelData)
                    }
                }
                GkButton {
                    objectName: "settingsRepositoryEdit" + row.index
                    text: t["settings.edit"]; tone: "ghost"
                    readonly property string accessibleLabel: t["settings.editNamed"].replace("{name}", row.modelData.name)
                    Accessible.name: accessibleLabel
                    onClicked: root.openForm(row.modelData.name, row.modelData.checks)
                }
            }
        }
        ColumnLayout {
            objectName: "settingsRepositoryForm"
            visible: root.formOpen
            spacing: theme.space8
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.hairline }
            Label {
                objectName: "settingsRepositoryEditing"
                visible: root.editing !== ""
                Layout.fillWidth: true; elide: Text.ElideMiddle
                text: root.editing; textFormat: Text.PlainText
                color: theme.ink; font.family: theme.mono; font.pixelSize: theme.fontBody
            }
            GkField {
                id: nameInput
                objectName: "settingsRepositoryInput"
                visible: root.editing === ""
                readonly property string accessibleLabel: t["setup.repository"]
                Accessible.name: accessibleLabel
                placeholderText: t["settings.repositoryPlaceholder"]
            }
            Small { text: t["setup.checks"] }
            GkField {
                id: checksInput
                objectName: "settingsRepositoryChecksInput"
                readonly property string accessibleLabel: t["setup.checks"]
                Accessible.name: accessibleLabel
                placeholderText: t["settings.checksPlaceholder"]
                enabled: !noChecks.checked
            }
            CheckBox {
                id: noChecks
                objectName: "settingsRepositoryNoChecks"
                text: t["setup.noChecks"]
                palette { windowText: theme.ink2; base: theme.inset; text: theme.accent; mid: theme.dim }
                readonly property string accessibleLabel: text
                Accessible.name: accessibleLabel
                onToggled: root.settingsViewModel.setNoChecks(checked)
            }
            Small { objectName: "settingsSha256Note"; text: t["settings.sha256Note"] }
            RowLayout {
                spacing: theme.space8
                GkButton {
                    objectName: "settingsRepositorySave"
                    text: t["settings.save"]; tone: "primary"
                    // Without a name for a check, an edit would keep the old ones.
                    enabled: root.editing === "" || noChecks.checked || checksInput.text.trim() !== ""
                    onClicked: root.settingsViewModel.addRepository(
                        root.editing || nameInput.text, checksInput.text)
                }
                GkButton {
                    objectName: "settingsRepositoryCancel"
                    text: t["reviews.cancel"]; tone: "ghost"
                    onClicked: {
                        root.closeForm()
                        root.settingsViewModel.forgetRepositoryError()
                    }
                }
                Item { Layout.fillWidth: true }
                GkButton {
                    objectName: "settingsRepositoryRemove"
                    visible: root.editing !== ""
                    text: t["settings.remove"]; tone: "danger"
                    readonly property string accessibleLabel: t["settings.removeNamed"].replace("{name}", root.editing)
                    Accessible.name: accessibleLabel
                    onClicked: root.settingsViewModel.removeRepository(root.editing)
                }
            }
        }
        Small {
            objectName: "settingsRepositoryMessage"
            readonly property string error: root.settingsViewModel?.repositoryError ?? ""
            visible: text !== ""
            text: error || (root.settingsViewModel?.repositoryNotice ?? "")
            color: error ? theme.beni : theme.matcha
        }
    }
}
