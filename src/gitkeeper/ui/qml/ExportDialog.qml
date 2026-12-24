import QtCore
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Asks what goes into the diagnostics zip, then where to save it, then says how it went.
GkDialog {
    id: root
    objectName: "exportDialog"
    property var settingsViewModel: null
    // True once this dialog has started an export: an older job's result is not its own.
    property bool started: false
    readonly property var t: i18n.strings

    function save(file) {
        started = true
        settingsViewModel.exportDiagnostics(file.toString(), replies.checked)
    }

    title: t["settings.diagnostics.exportTitle"]
    onAboutToShow: { started = false; replies.checked = false }
    Theme { id: theme }

    contentItem: ColumnLayout {
        spacing: theme.space8
        Label {
            Layout.fillWidth: true
            text: t["settings.diagnostics.exportHint"]; wrapMode: Text.Wrap
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
        }
        CheckBox {
            id: replies
            objectName: "exportReplies"
            text: t["settings.diagnostics.exportReplies"]; Accessible.name: text
            palette { windowText: theme.ink; base: theme.inset; text: theme.accent; mid: theme.dim }
        }
        DiagnosticsNotice {
            objectName: "exportNotice"
            Layout.fillWidth: true
            settingsViewModel: root.started ? root.settingsViewModel : null
        }
    }
    footer: Control {
        padding: theme.space12
        contentItem: RowLayout {
            spacing: theme.space8
            Item { Layout.fillWidth: true }
            GkButton {
                objectName: "exportClose"; text: t["panel.close"]; tone: "ghost"
                Accessible.name: text
                onClicked: root.close()
            }
            GkButton {
                objectName: "exportSave"; text: t["settings.diagnostics.saveAs"]; tone: "primary"
                Accessible.name: text
                enabled: !root.settingsViewModel?.diagnosticsBusy
                onClicked: { files.selectedFile = files.suggested(); files.open() }
            }
        }
    }

    FileDialog {
        id: files
        objectName: "exportFile"
        fileMode: FileDialog.SaveFile
        currentFolder: StandardPaths.writableLocation(StandardPaths.DownloadLocation)
        defaultSuffix: "zip"; nameFilters: ["Zip (*.zip)"]
        function suggested() {
            const day = Qt.formatDate(new Date(), "yyyy-MM-dd")
            return currentFolder + "/gitkeeper-diagnostics-" + day + ".zip"
        }
        onAccepted: root.save(selectedFile)
    }
}
