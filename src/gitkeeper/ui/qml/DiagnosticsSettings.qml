import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// What GitKeeper keeps about its runs on this computer, and how to hand it over or delete it.
Rectangle {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property var days: [3, 7, 14, 30]
    signal folderWanted()
    signal exportWanted()
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: t["diagnostics.title"]
    onVisibleChanged: if (visible) settingsViewModel?.refreshDiagnostics()
    Theme { id: theme }

    component Name: Label {
        Layout.fillWidth: true
        color: theme.ink; elide: Text.ElideRight
        font.family: theme.sans; font.pixelSize: theme.fontBody
    }
    component Hint: Label {
        Layout.fillWidth: true
        color: theme.ink2; wrapMode: Text.Wrap
        font.family: theme.sans; font.pixelSize: theme.fontCaption
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space12
        RowLayout {
            ColumnLayout {
                spacing: theme.space4
                Name { id: keepName; text: t["settings.diagnostics.keep"] }
                Hint { id: keepHint; text: t["settings.diagnostics.keepHint"] }
            }
            GkSwitch {
                objectName: "diagnosticsKeep"
                checked: root.settingsViewModel?.keepRuns ?? true
                Accessible.name: keepName.text; Accessible.description: keepHint.text
                onToggled: root.settingsViewModel.setKeepRuns(checked)
            }
        }
        RowLayout {
            ColumnLayout {
                spacing: theme.space4
                Name { id: daysName; text: t["settings.diagnostics.keepFor"] }
                Hint {
                    objectName: "diagnosticsUsed"
                    text: t["settings.diagnostics.used"].replace("{n}",
                        root.settingsViewModel?.diagnosticsUsed ?? 0)
                }
            }
            GkComboBox {
                objectName: "diagnosticsKeepDays"
                model: root.days.map(n => t["settings.diagnostics.days"].replace("{n}", n))
                currentIndex: root.days.indexOf(root.settingsViewModel?.keepDays ?? 14)
                Accessible.name: daysName.text; Accessible.description: currentText
                onActivated: (index) => root.settingsViewModel.setKeepDays(root.days[index])
            }
        }
        RowLayout {
            spacing: theme.space8
            GkButton {
                objectName: "diagnosticsOpenFolder"; text: t["settings.diagnostics.folder"]
                Accessible.name: text
                onClicked: root.folderWanted()
            }
            GkButton {
                objectName: "diagnosticsSettingsExport"; text: t["diagnostics.export"]
                Accessible.name: text
                onClicked: root.exportWanted()
            }
            Item { Layout.fillWidth: true }
            GkButton {
                objectName: "diagnosticsClear"; text: t["settings.diagnostics.clear"]; tone: "danger"
                Accessible.name: text
                enabled: !root.settingsViewModel?.diagnosticsBusy
                onClicked: clearDialog.open()
            }
        }
        DiagnosticsNotice {
            objectName: "diagnosticsNotice"
            Layout.fillWidth: true
            settingsViewModel: root.settingsViewModel
        }

        GkDialog {
            id: clearDialog
            objectName: "diagnosticsClearDialog"
            title: t["settings.diagnostics.clearTitle"]
            contentItem: Hint { text: t["settings.diagnostics.clearWarning"] }
            footer: Control {
                padding: theme.space12
                contentItem: RowLayout {
                    spacing: theme.space8
                    Item { Layout.fillWidth: true }
                    GkButton {
                        objectName: "diagnosticsClearCancel"; text: t["reviews.cancel"]; tone: "ghost"
                        Accessible.name: text
                        onClicked: clearDialog.close()
                    }
                    GkButton {
                        objectName: "diagnosticsClearConfirm"; text: t["settings.diagnostics.clear"]
                        tone: "danger"; Accessible.name: text
                        onClicked: { clearDialog.close(); root.settingsViewModel.clearDiagnostics() }
                    }
                }
            }
        }
    }
}
