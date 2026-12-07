import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var settingsViewModel: null
    property bool active: false
    onActiveChanged: if (active && root.settingsViewModel) root.settingsViewModel.refreshConnections()

    Theme { id: theme }

    component GkField: TextField {
        id: field; Layout.fillWidth: true; color: theme.text; placeholderTextColor: theme.dim
        font.pixelSize: 12; leftPadding: 11; rightPadding: 11; topPadding: 8; bottomPadding: 8
        background: Rectangle {
            radius: theme.radiusSmall; color: theme.inset; border.width: 1
            border.color: field.activeFocus ? theme.accent : theme.hairlineSoft
        }
    }

    function updateColor(state) {
        if (state === "current" || state === "updated") return theme.pass
        if (state === "behind") return theme.accent
        if (state === "dirty" || state === "error") return theme.fail
        return theme.muted
    }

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

            ColumnLayout {
                id: repositories
                objectName: "settingsRepositories"
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: "Repositories"
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsRepositoryWatchedNote"
                    text: "All configured repositories are watched."
                    textFormat: Text.PlainText
                    color: theme.muted; font.pixelSize: 11
                    Accessible.name: text
                }
                Repeater {
                    model: root.settingsViewModel ? root.settingsViewModel.repositories : []
                    delegate: ColumnLayout {
                        Layout.fillWidth: true
                        RowLayout {
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                objectName: "settingsRepositoryName" + index
                                text: modelData.name + "  [" + modelData.checks + "]"
                                elide: Text.ElideRight; color: theme.textStrong; font.pixelSize: 12
                            }
                            GkButton {
                                objectName: "settingsRepositoryRemove" + index
                                text: "Remove"; tone: "secondary"; compact: true
                                property string accessibleLabel: "Remove " + modelData.name
                                Accessible.name: accessibleLabel
                                onClicked: root.settingsViewModel.removeRepository(modelData.name)
                            }
                        }
                    }
                }
                GkField {
                    id: repositoryInput; objectName: "settingsRepositoryInput"
                    property string accessibleLabel: "Repository or pull request URL"
                    Accessible.name: accessibleLabel
                    placeholderText: "owner/repo or https://github.com/owner/repo"
                }
                GkField {
                    id: repositoryChecks; objectName: "settingsRepositoryChecksInput"
                    property string accessibleLabel: "Required check names"
                    Accessible.name: accessibleLabel
                    placeholderText: "build, test"
                }
                GkButton {
                    objectName: "settingsRepositoryAdd"
                    text: "Add repository"
                    property string accessibleLabel: "Add the repository"
                    Accessible.name: accessibleLabel
                    tone: "primary"; compact: true
                    onClicked: root.settingsViewModel.addRepository(
                        repositoryInput.text, repositoryChecks.text)
                }
                Label {
                    objectName: "settingsRepositoryMessage"; visible: text !== ""
                    Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 10
                    text: root.settingsViewModel
                        ? (root.settingsViewModel.repositoryError
                            || root.settingsViewModel.repositoryNotice) : ""
                    color: root.settingsViewModel && root.settingsViewModel.repositoryError !== ""
                        ? theme.fail : theme.pass
                    Accessible.name: text
                }
            }

            ColumnLayout {
                id: connections
                objectName: "settingsConnections"
                Layout.fillWidth: true; spacing: 6

                Label {
                    text: "Connections"; Accessible.name: text
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                }
                Label { objectName: "settingsGithubStatus"; Accessible.name: text; color: theme.muted; font.family: theme.mono; font.pixelSize: 10
                    text: "GitHub: " + (root.settingsViewModel ? root.settingsViewModel.connections.github : "") + (root.settingsViewModel && root.settingsViewModel.connections.account ? " · @" + root.settingsViewModel.connections.account : "") + "\nOpenCode: " + (root.settingsViewModel ? root.settingsViewModel.connections.opencode : "") }
                Label { objectName: "settingsConfigOwner"; Accessible.name: text; color: theme.dim; font.family: theme.mono; font.pixelSize: 10; visible: root.settingsViewModel && root.settingsViewModel.configOwner !== ""
                    text: "Config owner: " + (root.settingsViewModel ? root.settingsViewModel.configOwner : "") }
                Label {
                    objectName: "settingsGithubError"; Accessible.name: text
                    visible: root.settingsViewModel && (root.settingsViewModel.connectionsError !== ""
                        || root.settingsViewModel.connections.github_error)
                    text: root.settingsViewModel ? (root.settingsViewModel.connectionsError
                        || root.settingsViewModel.connections.github_error || "") : ""
                    wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                }
                Label {
                    objectName: "settingsOpencodeError"; Accessible.name: text
                    visible: root.settingsViewModel && root.settingsViewModel.connections.opencode_error
                    text: root.settingsViewModel ? (root.settingsViewModel.connections.opencode_error || "") : ""
                    wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                }
                RowLayout {
                    spacing: 6
                    GkButton {
                        objectName: "settingsRefreshConnections"; text: "Check again"
                        property string accessibleLabel: "Check the GitHub and OpenCode connections"
                        Accessible.name: accessibleLabel; tone: "secondary"; compact: true
                        onClicked: root.settingsViewModel.refreshConnections()
                    }
                    GkButton {
                        objectName: "settingsSignIn"; text: "Sign in"
                        property string accessibleLabel: "Open a terminal to sign in"
                        Accessible.name: accessibleLabel; tone: "primary"; compact: true
                        onClicked: root.settingsViewModel.signIn()
                    }
                    GkButton {
                        objectName: "settingsSignOut"; text: "Sign out"
                        property string accessibleLabel: "Sign out of the GitHub CLI"
                        Accessible.name: accessibleLabel; tone: "danger"; compact: true
                        implicitHeight: 32; onClicked: signOutDialog.open()
                    }
                }
                Label {
                    objectName: "settingsSignOutFeedback"; Accessible.name: text
                    visible: text !== ""
                    text: root.settingsViewModel ? (root.settingsViewModel.signOutError
                        || root.settingsViewModel.signOutNotice || root.settingsViewModel.signInNotice) : ""
                    wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 10
                    color: root.settingsViewModel && root.settingsViewModel.signOutError !== "" ? theme.fail : theme.pass
                }
            }

            Label {
                text: "Motion preference"
                color: theme.muted
                font.pixelSize: 12
                Accessible.name: text
            }
            GkComboBox {
                id: motionPreference
                objectName: "settingsMotionPreference"
                Layout.fillWidth: true
                model: ["system", "reduced", "disabled"]
                Accessible.name: "Motion preference"
                onActivated: root.settingsViewModel.set_motion_preference(currentText)
            }

            ColumnLayout {
                id: updates
                objectName: "settingsUpdates"
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: "Updates"
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsUpdateDetail"
                    text: root.settingsViewModel ? root.settingsViewModel.updateDetail : ""
                    visible: text !== ""
                    textFormat: Text.PlainText
                    color: theme.dim
                    font.family: theme.mono
                    font.pixelSize: 10
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsUpdateStatus"
                    text: root.settingsViewModel ? root.settingsViewModel.updateMessage : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    color: root.settingsViewModel
                        ? root.updateColor(root.settingsViewModel.updateState)
                        : theme.muted
                    font.pixelSize: 11
                    Accessible.name: text
                }
                RowLayout {
                    spacing: 6
                    GkButton {
                        objectName: "settingsCheckUpdates"
                        text: "Check for updates"
                        property string accessibleLabel: "Check for updates"
                        Accessible.name: accessibleLabel
                        tone: "secondary"
                        compact: true
                        enabled: root.settingsViewModel && !root.settingsViewModel.updateBusy
                            && root.settingsViewModel.updateState !== "unavailable"
                        onClicked: root.settingsViewModel.checkForUpdates()
                    }
                    GkButton {
                        objectName: "settingsUpdateNow"
                        text: "Update now"
                        property string accessibleLabel: "Update GitKeeper now"
                        Accessible.name: accessibleLabel
                        tone: "primary"
                        compact: true
                        visible: root.settingsViewModel && root.settingsViewModel.updateAvailable
                            && root.settingsViewModel.updateState !== "updating"
                            && root.settingsViewModel.updateMode === "source"
                        enabled: root.settingsViewModel && !root.settingsViewModel.updateBusy
                        onClicked: root.settingsViewModel.applyUpdate()
                    }
                    GkButton {
                        objectName: "settingsOpenRelease"
                        text: "Open release page"
                        property string accessibleLabel: "Open the GitKeeper release page"
                        Accessible.name: accessibleLabel
                        tone: "primary"
                        compact: true
                        visible: root.settingsViewModel && root.settingsViewModel.updateAvailable
                            && root.settingsViewModel.updateMode === "packaged"
                        onClicked: Qt.openUrlExternally(root.settingsViewModel.updateUrl)
                    }
                }
            }

            ColumnLayout {
                id: autopilot
                objectName: "settingsAutopilot"
                Layout.fillWidth: true
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Label {
                        text: "Autopilot"
                        color: theme.text
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        Accessible.name: text
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        objectName: "settingsAutopilotState"
                        text: root.settingsViewModel && root.settingsViewModel.autopilotEnabled
                            ? "On" : "Off"
                        color: root.settingsViewModel && root.settingsViewModel.autopilotEnabled
                            ? theme.pass : theme.muted
                        font.pixelSize: 11
                        Accessible.name: text
                    }
                    Switch {
                        objectName: "settingsAutopilotSwitch"
                        checked: root.settingsViewModel
                            ? root.settingsViewModel.autopilotEnabled : false
                        Accessible.name: "Autopilot"
                        palette.highlight: theme.accent
                        palette.text: theme.text
                        onToggled: {
                            if (root.settingsViewModel) {
                                root.settingsViewModel.setAutopilotEnabled(checked)
                            }
                        }
                    }
                }
                Label {
                    objectName: "settingsAutopilotPending"
                    visible: root.settingsViewModel && root.settingsViewModel.autopilotPending
                    text: "Restart GitKeeper to apply."
                    color: theme.accent
                    font.pixelSize: 10
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsAutopilotError"
                    visible: root.settingsViewModel
                        && root.settingsViewModel.autopilotError !== ""
                    text: root.settingsViewModel ? root.settingsViewModel.autopilotError : ""
                    textFormat: Text.PlainText
                    color: theme.fail
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Accessible.name: text
                }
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
                GkComboBox {
                    objectName: "settingsReviewAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: "Add a review model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    model: root.settingsViewModel ? root.settingsViewModel.catalogModels : []
                    Accessible.name: accessibleLabel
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
                GkComboBox {
                    objectName: "settingsWorkerAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: "Add a worker model"
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    model: root.settingsViewModel ? root.settingsViewModel.catalogModels : []
                    Accessible.name: accessibleLabel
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

    Dialog {
        id: signOutDialog; objectName: "settingsSignOutDialog"; modal: true; standardButtons: Dialog.NoButton; title: "Sign out of GitHub CLI"; width: 420
        palette.window: theme.surface; palette.windowText: theme.text
        palette.text: theme.text; palette.button: theme.raised
        palette.buttonText: theme.text; palette.mid: theme.buttonLine
        palette.highlight: theme.accent; palette.highlightedText: theme.accentInk
        contentItem: Text {
            objectName: "settingsSignOutWarning"; Accessible.name: text; textFormat: Text.PlainText; wrapMode: Text.Wrap
            text: "Sign out of the GitHub CLI? Other local tools will also lose access."; color: theme.text; font.pixelSize: 12
        }
        footer: RowLayout {
            spacing: 8; Item { Layout.fillWidth: true }
            GkButton { objectName: "settingsSignOutCancel"; text: "Cancel"; Accessible.name: "Cancel sign out"; tone: "ghost"; compact: true; onClicked: signOutDialog.close() }
            GkButton { objectName: "settingsSignOutConfirm"; text: "Sign out"; Accessible.name: "Confirm GitHub CLI sign out"; tone: "danger"; compact: true; onClicked: { if (root.settingsViewModel) root.settingsViewModel.signOut(); signOutDialog.close() } }
        }
    }
}
