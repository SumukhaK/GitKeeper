import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// What Windows tells the owner while the window is hidden or behind others.
ColumnLayout {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings

    spacing: theme.space12
    Theme { id: theme }

    component Choice: RowLayout {
        id: choice
        required property string name
        property string hint: ""
        required property string key
        ColumnLayout {
            spacing: theme.space4
            Label {
                Layout.fillWidth: true
                text: choice.name; elide: Text.ElideRight
                color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontBody
            }
            Label {
                Layout.fillWidth: true
                visible: text !== ""; text: choice.hint; wrapMode: Text.Wrap
                color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
            }
        }
        Switch {
            id: toggle
            objectName: choice.key
            function saved() { return root.settingsViewModel?.notify[choice.key] ?? false }
            checked: saved()
            Accessible.name: choice.name; Accessible.description: choice.hint
            palette.highlight: theme.accent; palette.text: theme.text
            onToggled: {
                root.settingsViewModel.setNotify(choice.key, checked)
                checked = Qt.binding(saved)  // Goes back when it could not be saved.
            }
        }
    }

    Choice { key: "notify.windows"; name: t["settings.notifyWindows"]; hint: t["settings.notifyWindowsHint"] }
    Choice { key: "notify.limits"; name: t["settings.notifyLimits"] }
}
