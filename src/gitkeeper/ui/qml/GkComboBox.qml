import QtQuick
import QtQuick.Controls
import QtQuick.Shapes

ComboBox {
    id: control

    Theme { id: theme }

    font.family: theme.sans
    font.pixelSize: theme.fontBody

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
    readonly property color optionHighlightFill: theme.hover
    readonly property color optionHighlightText: theme.ink
    readonly property color controlFill: theme.raised
    readonly property color controlHoverFill: theme.hover
    readonly property color controlLine: theme.buttonLine
    readonly property color chevronInk: theme.mutedSoft

    background: Rectangle {
        implicitWidth: 140
        implicitHeight: 36

        radius: theme.radiusSmall
        color: control.down || control.hovered ? control.controlHoverFill : control.controlFill
        border.color: control.controlLine
        border.width: 1
    }

    indicator: Item {
        // Basic's indicator footprint, so the closed control keeps its implicit size.
        implicitWidth: 40
        implicitHeight: 28

        x: control.mirrored ? control.padding : control.width - width - control.padding
        y: control.topPadding + (control.availableHeight - height) / 2
        opacity: control.enabled ? 1 : 0.3

        Shape {
            anchors.centerIn: parent
            width: 12
            height: 12
            preferredRendererType: Shape.GeometryRenderer

            ShapePath {
                strokeColor: control.chevronInk
                strokeWidth: 1.5
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                startX: 2
                startY: 4.5

                PathLine { x: 6; y: 8.5 }
                PathLine { x: 10; y: 4.5 }
            }
        }
    }

    delegate: ItemDelegate {
        id: item

        required property int index
        required property string modelData

        width: control.width
        implicitHeight: 28
        highlighted: control.highlightedIndex === index
        hoverEnabled: control.hoverEnabled

        contentItem: Text {
            leftPadding: 10
            rightPadding: 10
            text: item.modelData
            textFormat: Text.PlainText
            color: item.highlighted ? control.optionHighlightText : control.optionText
            font: control.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideMiddle
        }

        background: Rectangle {
            radius: theme.radiusSmall
            color: item.highlighted ? control.optionHighlightFill : "transparent"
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

        onOpened: options.positionViewAtIndex(options.currentIndex, ListView.Contain)

        contentItem: ListView {
            id: options; objectName: "comboOptions"
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            highlightFollowsCurrentItem: false
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            boundsBehavior: Flickable.StopAtBounds
            ScrollIndicator.vertical: ScrollIndicator {}
        }
    }
}
