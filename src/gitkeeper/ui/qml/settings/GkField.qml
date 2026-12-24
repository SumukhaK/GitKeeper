import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

TextField {
    id: field; Layout.fillWidth: true; color: theme.text; placeholderTextColor: theme.dim
    font.pixelSize: 12; leftPadding: 11; rightPadding: 11; topPadding: 8; bottomPadding: 8
    Theme { id: theme }
    background: Rectangle {
        radius: theme.radiusSmall; color: theme.inset; border.width: 1
        border.color: field.activeFocus ? theme.accent : theme.hairlineSoft
    }
}
