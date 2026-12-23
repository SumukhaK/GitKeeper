import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The build that runs right now, from the same card as Home's Builder.
Rectangle {
    id: root
    required property var card
    property int hue: 0
    objectName: "queueNow"
    implicitHeight: 44
    radius: theme.radiusControl; color: theme.s1
    border.width: 1; border.color: theme.workingEdge
    Accessible.role: Accessible.StaticText
    Accessible.name: [now.text, card.headline, card.model, card.timer].filter(Boolean).join(", ")
    Theme { id: theme }

    component Words: Label {
        textFormat: Text.PlainText; elide: Text.ElideRight
        color: theme.ink; font.family: theme.sans; font.pixelSize: theme.fontCaption
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: theme.space12; anchors.rightMargin: theme.space12
        spacing: theme.space12
        Words { id: now; text: i18n.strings["queuePage.now"]; color: theme.ink2 }
        RepositorySeal { task: ({seal: root.card.seal || "", hue: root.hue}) }
        Words {
            Layout.fillWidth: true
            text: root.card.headline || ""
            font.pixelSize: theme.fontBody; font.weight: Font.DemiBold
        }
        Rectangle {
            visible: model.text !== ""
            implicitWidth: model.implicitWidth + 2 * theme.space8
            implicitHeight: model.implicitHeight + 4
            radius: theme.radiusChip; color: theme.s3
            Words { id: model; anchors.centerIn: parent; text: root.card.model || ""; font.family: theme.mono }
        }
        Words { text: root.card.timer || ""; font.family: theme.mono }
    }
}
