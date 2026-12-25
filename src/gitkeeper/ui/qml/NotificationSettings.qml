import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// What Windows tells the owner while the window is hidden or behind others.
Rectangle {
    id: root
    property var settingsViewModel: null
    readonly property var t: i18n.strings
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Accessible.role: Accessible.Grouping; Accessible.name: t["settings.notifications"]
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
        GkSwitch {
            id: toggle
            objectName: choice.key
            function saved() { return root.settingsViewModel?.notify[choice.key] ?? false }
            checked: saved()
            Accessible.name: choice.name; Accessible.description: choice.hint
            onToggled: {
                root.settingsViewModel.setNotify(choice.key, checked)
                checked = Qt.binding(saved)  // Goes back when it could not be saved.
            }
        }
    }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space12
        Choice { key: "notify.windows"; name: t["settings.notifyWindows"]; hint: t["settings.notifyWindowsHint"] }
        Choice { key: "notify.limits"; name: t["settings.notifyLimits"] }
    }
}
