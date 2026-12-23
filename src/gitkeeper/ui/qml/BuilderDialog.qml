import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The builder asks for a handscroll of its own: indigo paper, two rollers,
// and a "build" hanko. Same craft as the merge scroll, different action.
Dialog {
    id: dialog
    objectName: "nextTaskDialog"
    property var homeViewModel: null
    signal startRequested(string repository, int number)
    readonly property var t: i18n.strings
    // Kept from when it opens: a refresh must not swap the task being confirmed.
    property string repository: ""
    property int number: 0
    property string body: ""
    onAboutToShow: {
        repository = homeViewModel.nextTaskRepository
        number = homeViewModel.nextTaskNumber
        body = t["nextTask.dialogBody"].replace("{repo}", repository).replace("{n}", number)
            .replace("{branch}", homeViewModel.nextTaskBranch)
            .replace("{model}", homeViewModel.nextTaskModel)
    }
    modal: true
    title: t["nextTask.dialogTitle"]
    parent: Overlay.overlay; anchors.centerIn: parent
    width: 460; standardButtons: Dialog.NoButton
    padding: 0
    palette.window: "#151C28"
    palette.windowText: "#DDE6F5"
    palette.text: "#DDE6F5"
    palette.button: "#243149"
    palette.buttonText: "#DDE6F5"
    palette.mid: "#2C3A52"
    palette.highlight: "#4F7CC9"
    palette.highlightedText: "#F4F7FD"

    background: Item {
        Rectangle {
            id: builderPaper
            anchors.fill: parent
            radius: 4
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#18202E" }
                GradientStop { position: 0.5; color: "#151C28" }
                GradientStop { position: 1.0; color: "#0F141D" }
            }
            border.width: 1
            border.color: "#2C3A52"
        }

        // Faint fibres in the paper. Static: nothing moves at rest.
        Canvas {
            anchors.fill: builderPaper
            renderStrategy: Canvas.Immediate
            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = "rgba(190, 210, 240, 0.045)"
                ctx.lineWidth = 1
                var seed = 29
                function rnd() {
                    seed = (seed * 1103515245 + 12345) % 2147483648
                    return seed / 2147483648
                }
                for (var i = 0; i < 46; i++) {
                    var y = rnd() * height
                    var x = rnd() * width * 0.5
                    var len = width * (0.12 + rnd() * 0.5)
                    ctx.beginPath()
                    ctx.moveTo(x, y)
                    ctx.lineTo(x + len, y + rnd() * 2 - 1)
                    ctx.stroke()
                }
            }
        }

        // Rollers down each side, with dark end caps.
        Rectangle {
            width: 8; height: parent.height + 24
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left; anchors.leftMargin: -5
            radius: 3; color: "#243149"; border.width: 1; border.color: "#3C4F70"
            Rectangle {
                width: parent.width; height: 3; radius: 1.5
                anchors.top: parent.top; anchors.topMargin: 4
                color: "#3C4F70"; opacity: 0.7
            }
        }
        Rectangle {
            width: 8; height: parent.height + 24
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right; anchors.rightMargin: -5
            radius: 3; color: "#243149"; border.width: 1; border.color: "#3C4F70"
            Rectangle {
                width: parent.width; height: 3; radius: 1.5
                anchors.top: parent.top; anchors.topMargin: 4
                color: "#3C4F70"; opacity: 0.7
            }
        }
        Rectangle {
            width: 14; height: 8; radius: 3
            anchors.left: parent.left; anchors.leftMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
            color: "#2C3A52"
        }
        Rectangle {
            width: 14; height: 8; radius: 3
            anchors.right: parent.right; anchors.rightMargin: -7; anchors.top: parent.top; anchors.topMargin: -5
            color: "#2C3A52"
        }
        Rectangle {
            width: 14; height: 8; radius: 3
            anchors.left: parent.left; anchors.leftMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
            color: "#2C3A52"
        }
        Rectangle {
            width: 14; height: 8; radius: 3
            anchors.right: parent.right; anchors.rightMargin: -7; anchors.bottom: parent.bottom; anchors.bottomMargin: -5
            color: "#2C3A52"
        }
    }

    header: Item {
        implicitHeight: 78
        Row {
            anchors.left: parent.left; anchors.leftMargin: 30
            anchors.verticalCenter: parent.verticalCenter
            spacing: 14
            Rectangle {
                width: 40; height: 40; radius: 5
                color: "#4F7CC9"; border.width: 1; border.color: "#EAF0FB"
                Text {
                    objectName: "nextTaskBuilderHankoText"
                    anchors.centerIn: parent
                    text: "建"; color: "#F4F7FD"
                    font.family: "MS Gothic"; font.pixelSize: 23
                    Accessible.name: "Hanko seal"
                }
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Text {
                    objectName: "nextTaskBuilderTitleText"
                    text: dialog.title
                    color: "#E8EEF8"
                    font.family: "Georgia"; font.pixelSize: 19; font.weight: Font.DemiBold
                }
                Rectangle {
                    width: 72; height: 2; radius: 1
                    color: "#4F7CC9"; opacity: 0.9
                }
            }
        }
    }

    contentItem: Item {
        implicitHeight: dialogBody.implicitHeight + 16
        Text {
            id: dialogBody
            objectName: "nextTaskDialogText"
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.leftMargin: 30; anchors.rightMargin: 30; anchors.topMargin: 2
            text: dialog.body
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: "#CDD8E8"
            font.family: "Georgia"; font.pixelSize: 13; lineHeight: 1.35
        }
    }

    footer: Item {
        implicitHeight: 64
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 30; anchors.rightMargin: 26
            anchors.topMargin: 6; anchors.bottomMargin: 16
            spacing: 10
            Item { Layout.fillWidth: true }
            GkButton {
                objectName: "nextTaskDialogCancel"
                text: t["reviews.cancel"]; tone: "ghost"; compact: true
                foreground: "#A9B4C7"
                onClicked: dialog.close()
            }
            GkButton {
                objectName: "nextTaskDialogStart"
                text: t["home.start"]; tone: "primary"; compact: true
                fill: "#4F7CC9"; foreground: "#F4F7FD"
                onClicked: {
                    dialog.startRequested(dialog.repository, dialog.number)
                    dialog.close()
                }
            }
        }
    }
}
