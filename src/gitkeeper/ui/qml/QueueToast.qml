import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Says for 4 seconds what the last change did, and takes it back.
Rectangle {
    id: root
    property string text: ""
    signal undoRequested()

    function show(words) {
        text = words
        if (words) timer.restart()
    }

    objectName: "queueToast"
    visible: text !== ""
    implicitWidth: line.implicitWidth + 2 * theme.space12
    implicitHeight: 44
    radius: theme.radiusControl
    color: theme.s3; border.width: 1; border.color: theme.controlLine
    Theme { id: theme }
    Timer { id: timer; objectName: "queueToastTimer"; interval: 4000; onTriggered: root.text = "" }

    RowLayout {
        id: line
        anchors.centerIn: parent
        spacing: theme.space12
        Label {
            text: root.text; textFormat: Text.PlainText
            color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontBody
        }
        GkButton {
            objectName: "queueUndo"
            Layout.preferredHeight: 32
            focusPolicy: Qt.NoFocus  // Ctrl+Z does the same from the keyboard
            tone: "ghost"; text: i18n.strings["queuePage.undo"]; Accessible.name: text
            onClicked: root.undoRequested()
        }
    }
}
