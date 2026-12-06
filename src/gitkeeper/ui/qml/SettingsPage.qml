import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var settingsViewModel: null

    Theme { id: theme }

    Flickable {
        id: settingsScroll
        objectName: "settingsScroll"
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: settingsColumn.implicitHeight + 24
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            palette.mid: theme.buttonLine
            palette.window: theme.raised
        }

        ColumnLayout {
            id: settingsColumn
            x: 2
            y: 2
            width: settingsScroll.width - 12
            spacing: 14

            Label {
                text: "Motion preference"
                color: theme.muted
                font.pixelSize: 12
                Accessible.name: text
            }
            ComboBox {
                id: motionPreference
                objectName: "settingsMotionPreference"
                Layout.fillWidth: true
                model: ["system", "reduced", "disabled"]
                Accessible.name: "Motion preference"
                palette.button: theme.raised
                palette.buttonText: theme.text
                palette.text: theme.text
                palette.mid: theme.buttonLine
                palette.base: theme.inset
                palette.window: theme.surface
                palette.windowText: theme.text
                palette.highlight: theme.accent
                palette.highlightedText: theme.accentInk
                onActivated: root.settingsViewModel.set_motion_preference(currentText)
            }

            ColumnLayout {
                id: autopilotModels
                objectName: "settingsAutopilotModels"
                visible: root.settingsViewModel && root.settingsViewModel.autopilotEnabled
                Layout.fillWidth: true
                spacing: 10

                Label {
                    text: "Autopilot models"
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsLadderSource"
                    text: "Ladders: " + (root.settingsViewModel ? root.settingsViewModel.ladderSource : "")
                    textFormat: Text.PlainText
                    color: theme.dim
                    font.family: theme.mono
                    font.pixelSize: 10
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsCatalogError"
                    visible: root.settingsViewModel && root.settingsViewModel.catalogError !== ""
                    text: (root.settingsViewModel ? root.settingsViewModel.catalogError : "")
                        + "  Run `opencode auth login`, then Refresh, to load your Go plan."
                    textFormat: Text.PlainText
                    color: theme.fail
                    font.pixelSize: 11
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsValidationError"
                    visible: root.settingsViewModel && root.settingsViewModel.validationError !== ""
                    text: root.settingsViewModel ? root.settingsViewModel.validationError : ""
                    textFormat: Text.PlainText
                    color: theme.fail
                    font.pixelSize: 11
                    Accessible.name: text
                }

                Label {
                    text: "Review models"
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Layout.topMargin: 4
                    Accessible.name: text
                }
                Repeater {
                    model: root.settingsViewModel ? root.settingsViewModel.reviewModels : []
                    delegate: RowLayout {
                        objectName: "settingsReviewModel" + index
                        property string accessibleLabel: "Review models model " + modelData.id
                        spacing: 4
                        Layout.fillWidth: true

                        Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: modelData.id
                            textFormat: Text.PlainText
                            color: theme.textStrong
                            font.pixelSize: 12
                            Accessible.name: text
                        }
                        Label {
                            objectName: "settingsReviewNotInPlan" + index
                            text: "not in your Go plan"
                            visible: !modelData.inGoPlan
                            color: theme.fail
                            font.pixelSize: 11
                            Accessible.name: text
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewMoveUp" + index
                            text: "Move up"
                            property string accessibleLabel: "Review models move up " + modelData.id
                            enabled: index > 0
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("review", index, -1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewMoveDown" + index
                            text: "Move down"
                            property string accessibleLabel: "Review models move down " + modelData.id
                            enabled: index
                                < (root.settingsViewModel ? root.settingsViewModel.reviewModels.length - 1 : 0)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("review", index, 1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewRemove" + index
                            text: "Remove"
                            property string accessibleLabel: "Review models remove " + modelData.id
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.removeModel("review", index)
                        }
                    }
                }
                Label {
                    objectName: "settingsReviewAddLabel"
                    text: "Add model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    color: theme.muted
                    font.pixelSize: 11
                    Accessible.name: text
                }
                ComboBox {
                    objectName: "settingsReviewAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: "Add a review model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    model: root.settingsViewModel ? root.settingsViewModel.catalogModels : []
                    Accessible.name: accessibleLabel
                    palette.button: theme.raised
                    palette.buttonText: theme.text
                    palette.text: theme.text
                    palette.mid: theme.buttonLine
                    palette.base: theme.inset
                    palette.window: theme.surface
                    palette.windowText: theme.text
                    palette.highlight: theme.accent
                    palette.highlightedText: theme.accentInk
                    onActivated: root.settingsViewModel.addModel("review", currentText)
                }

                Label {
                    text: "Fix models"
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Layout.topMargin: 4
                    Accessible.name: text
                }
                Repeater {
                    model: root.settingsViewModel ? root.settingsViewModel.workerModels : []
                    delegate: RowLayout {
                        objectName: "settingsWorkerModel" + index
                        property string accessibleLabel: "Fix models model " + modelData.id
                        spacing: 4
                        Layout.fillWidth: true

                        Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: modelData.id
                            textFormat: Text.PlainText
                            color: theme.textStrong
                            font.pixelSize: 12
                            Accessible.name: text
                        }
                        Label {
                            objectName: "settingsWorkerNotInPlan" + index
                            text: "not in your Go plan"
                            visible: !modelData.inGoPlan
                            color: theme.fail
                            font.pixelSize: 11
                            Accessible.name: text
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerMoveUp" + index
                            text: "Move up"
                            property string accessibleLabel: "Fix models move up " + modelData.id
                            enabled: index > 0
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("worker", index, -1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerMoveDown" + index
                            text: "Move down"
                            property string accessibleLabel: "Fix models move down " + modelData.id
                            enabled: index
                                < (root.settingsViewModel ? root.settingsViewModel.workerModels.length - 1 : 0)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("worker", index, 1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerRemove" + index
                            text: "Remove"
                            property string accessibleLabel: "Fix models remove " + modelData.id
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.removeModel("worker", index)
                        }
                    }
                }
                Label {
                    objectName: "settingsWorkerAddLabel"
                    text: "Add model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    color: theme.muted
                    font.pixelSize: 11
                    Accessible.name: text
                }
                ComboBox {
                    objectName: "settingsWorkerAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: "Add a worker model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    model: root.settingsViewModel ? root.settingsViewModel.catalogModels : []
                    Accessible.name: accessibleLabel
                    palette.button: theme.raised
                    palette.buttonText: theme.text
                    palette.text: theme.text
                    palette.mid: theme.buttonLine
                    palette.base: theme.inset
                    palette.window: theme.surface
                    palette.windowText: theme.text
                    palette.highlight: theme.accent
                    palette.highlightedText: theme.accentInk
                    onActivated: root.settingsViewModel.addModel("worker", currentText)
                }

                RowLayout {
                    spacing: 6
                    Layout.topMargin: 6
                    GkButton {
                        objectName: "settingsRefreshCatalog"
                        text: "Refresh"
                        property string accessibleLabel: "Refresh the OpenCode Go model list"
                        Accessible.name: accessibleLabel
                        tone: "secondary"
                        compact: true
                        onClicked: root.settingsViewModel.refreshCatalog()
                    }
                    GkButton {
                        objectName: "settingsSaveLadders"
                        text: "Save"
                        property string accessibleLabel: "Save the model ladders"
                        Accessible.name: accessibleLabel
                        tone: "primary"
                        compact: true
                        onClicked: root.settingsViewModel.save()
                    }
                    GkButton {
                        objectName: "settingsResetLadders"
                        text: "Reset to config file"
                        property string accessibleLabel: "Reset the model ladders to the config file"
                        Accessible.name: accessibleLabel
                        tone: "ghost"
                        compact: true
                        onClicked: root.settingsViewModel.resetToConfig()
                    }
                }
            }
        }
    }
}
