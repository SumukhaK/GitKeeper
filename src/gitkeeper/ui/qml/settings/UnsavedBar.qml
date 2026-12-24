import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Says how many changes to the model lists are not saved, and undoes or saves them.
ColumnLayout {
    id: root
    objectName: "settingsUnsavedBar"
    property var settingsViewModel: null
    readonly property int count: settingsViewModel?.unsavedChanges ?? 0
    readonly property var t: i18n.strings
    spacing: theme.space8
    Theme { id: theme }

    Label {
        objectName: "settingsValidationError"
        Layout.fillWidth: true; wrapMode: Text.Wrap
        visible: text !== ""
        text: root.settingsViewModel?.validationError ?? ""
        textFormat: Text.PlainText
        color: theme.beni; font.family: theme.sans; font.pixelSize: theme.fontCaption
        Accessible.name: text
    }
    RowLayout {
        spacing: theme.space12
        Label {
            objectName: "settingsUnsavedCount"
            Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; wrapMode: Text.Wrap
            text: t[root.count === 1 ? "settings.unsavedOne" : "settings.unsavedMany"]
                .replace("{n}", root.count)
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text
        }
        GkButton {
            objectName: "settingsUndoLadders"
            text: t["queuePage.undo"]; tone: "ghost"
            onClicked: root.settingsViewModel.undoLadders()
        }
        GkButton {
            objectName: "settingsSaveLadders"
            text: t["settings.save"]; tone: "primary"
            onClicked: root.settingsViewModel.save()
        }
    }
}
