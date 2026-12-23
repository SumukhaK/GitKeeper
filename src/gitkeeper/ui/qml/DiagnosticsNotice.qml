import QtQuick
import QtQuick.Controls

// How the last clear or change of a choice went.
Label {
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    readonly property string result: settingsViewModel?.diagnosticsState ?? ""

    visible: text !== ""
    text: !result || settingsViewModel.diagnosticsBusy ? ""
        : t["settings.diagnostics." + result].replace("{error}", settingsViewModel.diagnosticsError)
    textFormat: Text.PlainText; wrapMode: Text.Wrap
    color: result === "failed" ? theme.problem : theme.working
    font.family: theme.sans; font.pixelSize: theme.fontCaption
    Accessible.name: text
    Theme { id: theme }
}
