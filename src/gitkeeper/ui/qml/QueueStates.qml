import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// What the Queue page says when it has something other than rows to say.
ColumnLayout {
    id: root
    required property var model
    property bool building: false
    readonly property var t: i18n.strings
    readonly property bool empty: model.count === 0
    readonly property bool allBlocked: !empty && model.waiting === 0
    readonly property string note: model.loading || model.errors.length > 0 ? ""
        : empty ? (building ? "" : t["queuePage.empty"])
        : allBlocked ? t["queuePage.allBlocked"]
        : model.rows.length === 0 ? t["queuePage.noMatch"] : ""
    readonly property string offlineText: !model.offline ? ""
        : model.updated ? t["queuePage.offlineSince"].replace("{time}", model.updated)
        : t["queuePage.offline"]
    // An empty strip would still push the rows down.
    readonly property bool needed: note !== "" || model.offline || model.errors.length > 0
        || (model.loading && empty)
    spacing: theme.space8
    Theme { id: theme }

    component Words: Label {
        Layout.fillWidth: true
        textFormat: Text.PlainText; wrapMode: Text.Wrap
        color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontBody
        Accessible.name: text
    }
    component Banner: Rectangle {
        id: banner
        property alias text: words.text
        Layout.fillWidth: true
        implicitHeight: content.implicitHeight + 2 * theme.space8
        radius: theme.radiusControl; color: Qt.alpha(theme.problem, 0.1)
        RowLayout {
            id: content
            anchors.fill: parent; anchors.margins: theme.space8; anchors.leftMargin: theme.space12
            Words { id: words }
            GkButton {
                objectName: banner.objectName + "Retry"
                Layout.preferredHeight: 32
                text: t["queuePage.retry"]; Accessible.name: text + ": " + banner.text
                enabled: !root.model.loading
                onClicked: root.model.refresh()
            }
        }
    }

    Banner {
        objectName: "queueOffline"
        visible: root.model.offline; text: root.offlineText
    }
    Repeater {
        model: root.model.errors.filter(e => !root.model.offline || e.repository === "")
        Banner {
            required property var modelData
            objectName: "queueError" + modelData.repository
            text: modelData.repository === "" ? modelData.message
                : modelData.repository.split("/").pop() + ": " + modelData.message
        }
    }
    Words {
        objectName: "queueNote"
        visible: text !== ""; text: root.note; color: theme.ink2
    }
    Repeater {
        model: root.model.loading && root.empty ? 3 : 0
        Rectangle {
            objectName: "queueSkeleton"
            Layout.fillWidth: true
            implicitHeight: 52; radius: theme.radiusControl; color: theme.s1
            Accessible.ignored: true
        }
    }
}
