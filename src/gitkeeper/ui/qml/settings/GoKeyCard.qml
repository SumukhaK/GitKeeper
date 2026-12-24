import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// The key that lets Home show the limits of the OpenCode Go plan.
Rectangle {
    id: root
    objectName: "settingsGoSection"
    property var settingsViewModel: null
    property bool replacing: false
    readonly property bool saved: settingsViewModel?.goKeySet ?? false
    readonly property string notice: settingsViewModel?.goKeyNoticeKey ?? ""
    readonly property var t: i18n.strings
    visible: settingsViewModel?.showsGoKey ?? false
    implicitHeight: column.implicitHeight + 32
    radius: theme.radiusCard; color: theme.s1
    Theme { id: theme }

    ColumnLayout {
        id: column
        x: 20; y: 16
        width: parent.width - 40
        spacing: theme.space8
        RowLayout {
            spacing: theme.space12
            ColumnLayout {
                spacing: 2
                Label {
                    objectName: "settingsGoHeading"
                    Layout.fillWidth: true; wrapMode: Text.Wrap
                    text: t["settings.goHeading"]
                    color: theme.ink; font.family: theme.sans
                    font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
                    Accessible.role: Accessible.Heading; Accessible.name: text
                }
                Label {
                    objectName: "settingsGoKeyState"
                    Layout.fillWidth: true; wrapMode: Text.Wrap
                    text: t[root.notice || (root.saved ? "settings.goKeySaved" : "settings.goKeyMissing")]
                    color: root.notice.endsWith("Failed") ? theme.beni : theme.ink2
                    font.family: theme.sans; font.pixelSize: theme.fontCaption
                    Accessible.name: text
                }
            }
            GkButton {
                objectName: "settingsGoKeyReplace"
                visible: root.saved
                text: t["settings.goKeyReplace"]
                onClicked: { root.replacing = true; input.forceActiveFocus() }
            }
            GkButton {
                objectName: "settingsGoKeyClear"
                visible: root.saved
                text: t["settings.remove"]; tone: "danger"
                property string accessibleLabel: t["settings.goKeyClearAccessible"]
                Accessible.name: accessibleLabel
                onClicked: { root.replacing = false; root.settingsViewModel.clearGoKey() }
            }
        }
        RowLayout {
            visible: !root.saved || root.replacing
            spacing: theme.space8
            GkField {
                id: input
                objectName: "settingsGoKeyInput"
                echoMode: TextInput.Password
                readonly property bool masked: echoMode === TextInput.Password
                property string accessibleLabel: t["settings.goKey"]
                Accessible.name: accessibleLabel
                placeholderText: t["settings.goKey"]
            }
            GkButton {
                objectName: "settingsGoKeySave"
                text: t["settings.save"]; tone: "primary"
                property string accessibleLabel: t["settings.goKeySaveAccessible"]
                Accessible.name: accessibleLabel
                onClicked: {
                    root.settingsViewModel.saveGoKey(input.text)
                    input.text = ""
                    root.replacing = root.notice.endsWith("Failed")
                }
            }
        }
    }
}
