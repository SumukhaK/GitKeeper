import QtQuick
import QtQuick.Controls

// A switch whose track is coloured while it is on. Qt paints the track from `dark` (on) and
// `midlight` (off), and the knob from `window`.
Switch {
    id: control
    Theme { id: theme }
    palette {
        dark: theme.matcha
        midlight: theme.s3
        window: control.checked ? theme.canvas : theme.ink3
        mid: theme.controlLine
        highlight: theme.accent
    }
}
