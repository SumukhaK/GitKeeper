import QtQuick
import QtQuick.Controls

ComboBox {
    id: control

    Theme { id: theme }

    font.family: "Segoe UI"
    font.pixelSize: 11

    palette.button: theme.raised
    palette.buttonText: theme.text
    palette.text: theme.text
    palette.windowText: theme.text
    palette.mid: theme.buttonLine
    palette.base: theme.inset
    palette.window: theme.surface
    palette.dark: theme.hairline

    readonly property color popupFill: theme.surface
    readonly property color optionText: theme.text
    readonly property color optionHighlightFill: theme.accent
    readonly property color optionHighlightText: theme.accentInk

    delegate: ItemDelegate {
        id: item

        required property int index
        required property string modelData

        width: control.width
        implicitHeight: 28
        highlighted: control.highlightedIndex === index

        contentItem: Text {
            leftPadding: 10
            rightPadding: 10
            text: item.modelData
            textFormat: Text.PlainText
            color: item.highlighted ? control.optionHighlightText : control.optionText
            font: control.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        background: Rectangle {
            radius: theme.radiusSmall
            color: item.highlighted
                ? control.optionHighlightFill
                : item.hovered ? theme.hover : "transparent"
        }
    }

    popup: Popup {
        y: control.height + 2
        width: control.width
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 260)
        padding: 4

        background: Rectangle {
            radius: theme.radius
            color: control.popupFill
            border.color: theme.hairline
            border.width: 1
        }

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            boundsBehavior: Flickable.StopAtBounds
            ScrollIndicator.vertical: ScrollIndicator {}
        }
    }
}
