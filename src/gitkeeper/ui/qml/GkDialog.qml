import QtQuick
import QtQuick.Controls

// A question in the middle of the window, in the app's colours.
Dialog {
    Theme { id: theme }
    modal: true; standardButtons: Dialog.NoButton
    parent: Overlay.overlay; anchors.centerIn: parent
    width: 420
    palette.window: theme.surface; palette.windowText: theme.text
    palette.text: theme.text; palette.button: theme.raised
    palette.buttonText: theme.text; palette.mid: theme.buttonLine
    palette.highlight: theme.accent; palette.highlightedText: theme.accentInk
}
