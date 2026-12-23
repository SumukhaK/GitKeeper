import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "settingsPage"
    property string section: "models"
    onSectionChanged: settingsScroll.contentY = 0
    signal folderWanted()
    signal exportWanted()
    property var settingsViewModel: null
    property bool active: false
    readonly property var t: i18n.strings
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

    Column {
        id: menu
        objectName: "settingsMenu"
        property int currentIndex: 0
        readonly property var entries: [["models", t["settings.models"]], ["repositories", t["settings.repositories"]],
            ["notifications", t["settings.notifications"]], ["general", t["settings.general"]],
            ["diagnostics", t["diagnostics.title"]]]
        width: 160
        spacing: theme.space4
        activeFocusOnTab: true
        Accessible.role: Accessible.PageTabList; Accessible.name: t["nav.settings"]
        Keys.onUpPressed: currentIndex = Math.max(0, currentIndex - 1)
        Keys.onDownPressed: currentIndex = Math.min(entries.length - 1, currentIndex + 1)
        Keys.onReturnPressed: root.section = entries[currentIndex][0]
        Keys.onEnterPressed: root.section = entries[currentIndex][0]
        Repeater {
            model: menu.entries
            delegate: Rectangle {
                id: entry
                required property var modelData
                required property int index
                readonly property bool current: root.section === modelData[0]
                objectName: "settingsMenu_" + modelData[0]
                width: menu.width; height: 34; radius: theme.radiusControl
                color: current ? theme.s2 : "transparent"
                border.width: menu.activeFocus && menu.currentIndex === index ? 2 : 0
                border.color: theme.accent
                Accessible.role: Accessible.PageTab; Accessible.name: modelData[1]
                Accessible.selected: current
                Accessible.onPressAction: choose()
                function choose() { menu.currentIndex = index; root.section = modelData[0] }
                TapHandler { onTapped: entry.choose() }
                Label {
                    anchors.fill: parent; leftPadding: theme.space12; rightPadding: theme.space8
                    verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                    text: entry.modelData[1]
                    color: entry.current ? theme.ink : theme.ink2
                    font.family: theme.sans; font.pixelSize: theme.fontBody
                }
            }
        }
    }

    Flickable {
        id: settingsScroll
        objectName: "settingsScroll"
        anchors.fill: parent; anchors.leftMargin: menu.width + theme.space24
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
                objectName: "settingsVersion"
                text: "GitKeeper v" + (root.settingsViewModel ? root.settingsViewModel.version : "")
                visible: root.section === "general" && !!root.settingsViewModel?.version
                color: theme.dim; font.family: theme.mono; font.pixelSize: 10
                Accessible.name: text
            }
            Label {
                visible: root.section === "general"
                text: t["settings.language"]
                color: theme.muted
                font.pixelSize: 12
                Accessible.name: text
            }
            GkComboBox {
                objectName: "settingsLanguage"
                visible: root.section === "general"
                Layout.fillWidth: true
                model: i18n.languageLabels
                currentIndex: i18n.languageIndex
                Accessible.name: t["settings.language"]
                onActivated: i18n.select_language(currentIndex)
            }

            ColumnLayout {
                id: repositories
                objectName: "settingsRepositories"
                visible: root.section === "repositories"
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: t["settings.repositories"]
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsRepositoryWatchedNote"
                    text: t["settings.repositoriesNote"]
                    textFormat: Text.PlainText
                    color: theme.muted; font.pixelSize: 11
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsSha256Note"
                    text: t["settings.sha256Note"]
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap; Layout.fillWidth: true
                    color: theme.dim; font.pixelSize: 10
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
                                text: modelData.name + "  [" + (modelData.checks || t["setup.noChecks"]) + "]"
                                elide: Text.ElideRight; color: theme.textStrong; font.pixelSize: 12
                            }
                            GkButton {
                                objectName: "settingsRepositoryRemove" + index
                                text: t["settings.remove"]; tone: "secondary"; compact: true
                                property string accessibleLabel: t["settings.removeNamed"].replace("{name}", modelData.name)
                                Accessible.name: accessibleLabel
                                onClicked: root.settingsViewModel.removeRepository(modelData.name)
                            }
                        }
                    }
                }
                GkField {
                    id: repositoryInput; objectName: "settingsRepositoryInput"
                    property string accessibleLabel: t["setup.repository"]
                    Accessible.name: accessibleLabel
                    placeholderText: t["settings.repositoryPlaceholder"]
                }
                GkField {
                    id: repositoryChecks; objectName: "settingsRepositoryChecksInput"
                    property string accessibleLabel: t["setup.checks"]
                    Accessible.name: accessibleLabel
                    placeholderText: t["settings.checksPlaceholder"]
                    enabled: !repositoryNoChecks.checked
                }
                CheckBox {
                    id: repositoryNoChecks; objectName: "settingsRepositoryNoChecks"
                    text: t["setup.noChecks"]
                    palette { windowText: theme.muted; base: theme.inset; text: theme.accent; mid: theme.dim }
                    property string accessibleLabel: text
                    Accessible.name: accessibleLabel
                    onToggled: root.settingsViewModel.setNoChecks(checked)
                }
                GkButton {
                    objectName: "settingsRepositoryAdd"
                    text: t["settings.addRepository"]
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
                visible: root.section === "models"
                Layout.fillWidth: true; spacing: 6

                Label {
                    text: t["settings.connections"]; Accessible.name: text
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                }
                Label {
                    objectName: "settingsGithubStatus"; Accessible.name: text; color: theme.muted; font.family: theme.mono; font.pixelSize: 10
                    text: t["settings.github"] + (root.settingsViewModel ? root.settingsViewModel.connections.github : "") + (root.settingsViewModel && root.settingsViewModel.connections.account ? " · @" + root.settingsViewModel.connections.account : "") + "\n" + t["settings.opencode"] + (root.settingsViewModel ? root.settingsViewModel.connections.opencode : "")
                }
                Label { objectName: "settingsConfigOwner"; Accessible.name: text; color: theme.dim; font.family: theme.mono; font.pixelSize: 10; visible: root.settingsViewModel && root.settingsViewModel.configOwner !== ""
                    text: t["settings.configOwner"].replace("{owner}", root.settingsViewModel ? root.settingsViewModel.configOwner : "") }
                Label { objectName: "settingsOwnerHint"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.dim; font.pixelSize: 10
                    visible: root.settingsViewModel && root.settingsViewModel.configOwner !== ""
                    text: t["settings.ownerHint"] }
                Label { objectName: "settingsOwnerNotice"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.pass; font.pixelSize: 10
                    visible: text !== ""
                    text: root.settingsViewModel ? root.settingsViewModel.ownerNotice : "" }
                Label { objectName: "settingsGithubError"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                    visible: root.settingsViewModel && (root.settingsViewModel.connectionsError !== "" || root.settingsViewModel.connections.github_error)
                    text: root.settingsViewModel ? (root.settingsViewModel.connectionsError || root.settingsViewModel.connections.github_error || "") : "" }
                Label { objectName: "settingsOpencodeError"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; color: theme.fail; font.pixelSize: 10
                    visible: root.settingsViewModel && root.settingsViewModel.connections.opencode_error
                    text: root.settingsViewModel ? (root.settingsViewModel.connections.opencode_error || "") : "" }
                RowLayout {
                    spacing: 6
                    GkButton {
                        objectName: "settingsRefreshConnections"; text: t["settings.checkAgain"]
                        property string accessibleLabel: t["settings.connections"] + ": " + text
                        Accessible.name: accessibleLabel; tone: "secondary"; compact: true
                        onClicked: root.settingsViewModel.refreshConnections()
                    }
                    GkButton {
                        objectName: "settingsSignIn"; text: t["settings.signIn"]
                        tone: "primary"; compact: true
                        onClicked: root.settingsViewModel.signIn()
                    }
                    GkButton {
                        objectName: "settingsSignOut"; text: t["settings.signOut"]
                        tone: "danger"; compact: true
                        implicitHeight: 32; onClicked: signOutDialog.open()
                    }
                }
                Label { objectName: "settingsSignOutFeedback"; Accessible.name: text; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 10
                    visible: text !== ""
                    text: root.settingsViewModel ? (root.settingsViewModel.signOutError || root.settingsViewModel.signOutNotice || root.settingsViewModel.signInNotice) : ""
                    color: root.settingsViewModel && root.settingsViewModel.signOutError !== "" ? theme.fail : theme.pass }
                Label { objectName: "settingsProviders"; Accessible.name: text; Layout.topMargin: 4
                    text: t["settings.providers"].replace("{providers}",
                        root.settingsViewModel && root.settingsViewModel.providers
                            ? root.settingsViewModel.providers : t["settings.providersNone"])
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                    color: theme.text; font.pixelSize: 11 }
                Label { objectName: "settingsProvidersHint"; text: t["settings.providersHint"]
                    textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                    Accessible.name: text; color: theme.muted; font.pixelSize: 10 }
                ColumnLayout { objectName: "settingsGoSection"; Layout.fillWidth: true; spacing: 4
                    visible: root.settingsViewModel ? root.settingsViewModel.showsGoKey : false
                    Label { objectName: "settingsGoHeading"; text: t["settings.goHeading"]
                        Accessible.name: text; color: theme.text; font.pixelSize: 12
                        font.bold: true; Layout.topMargin: 4 }
                    Label { objectName: "settingsGoKeyLabel"; text: t["settings.goKeyHint"]; Accessible.name: text
                        color: theme.text; font.pixelSize: 11 }
                    Label { objectName: "settingsGoKeyState"; Accessible.name: text; font.pixelSize: 10
                        text: root.settingsViewModel && root.settingsViewModel.goKeySet
                            ? t["settings.goKeyConfigured"] : t["settings.goKeyMissing"]
                        color: root.settingsViewModel && root.settingsViewModel.goKeySet
                            ? theme.pass : theme.muted }
                    RowLayout { Layout.fillWidth: true; spacing: 6
                        GkField { id: goKeyInput; objectName: "settingsGoKeyInput"; echoMode: TextInput.Password
                            readonly property bool masked: echoMode === TextInput.Password
                            property string accessibleLabel: t["settings.goKey"]; Accessible.name: accessibleLabel
                            placeholderText: t["settings.goKey"] }
                        GkButton { objectName: "settingsGoKeySave"; text: t["settings.save"]
                            property string accessibleLabel: t["settings.goKeySaveAccessible"]
                            Accessible.name: accessibleLabel; tone: "primary"; compact: true
                            onClicked: { if (root.settingsViewModel) root.settingsViewModel.saveGoKey(goKeyInput.text); goKeyInput.text = "" } }
                        GkButton { objectName: "settingsGoKeyClear"; text: t["settings.remove"]
                            property string accessibleLabel: t["settings.goKeyClearAccessible"]
                            Accessible.name: accessibleLabel; tone: "secondary"; compact: true
                            onClicked: if (root.settingsViewModel) root.settingsViewModel.clearGoKey() }
                    }
                    Label { objectName: "settingsGoKeyStatus"; Accessible.name: text; visible: text !== ""
                        color: root.settingsViewModel && root.settingsViewModel.goKeyNoticeKey.endsWith("Failed")
                            ? theme.fail : theme.pass
                        font.pixelSize: 10
                        text: root.settingsViewModel && root.settingsViewModel.goKeyNoticeKey
                            ? t[root.settingsViewModel.goKeyNoticeKey] : "" }
                }
            }

            DiagnosticsSettings {
                visible: root.section === "diagnostics"
                Layout.fillWidth: true
                settingsViewModel: root.settingsViewModel
                onFolderWanted: root.folderWanted()
                onExportWanted: root.exportWanted()
            }

            Label {
                objectName: "settingsNoNotifications"
                visible: root.section === "notifications"
                text: t["settings.noNotifications"]
                color: theme.muted; font.pixelSize: 12
                Accessible.name: text
            }

            Label {
                visible: root.section === "general"
                text: t["settings.motion"]
                color: theme.muted
                font.pixelSize: 12
                Accessible.name: text
            }
            GkComboBox {
                id: motionPreference
                objectName: "settingsMotionPreference"
                visible: root.section === "general"
                Layout.fillWidth: true
                model: [t["settings.motionSystem"], t["settings.motionReduced"],
                    t["settings.motionDisabled"]]
                Accessible.name: t["settings.motion"]
                onActivated: root.settingsViewModel.set_motion_preference(
                    ["system", "reduced", "disabled"][currentIndex])
            }

            ColumnLayout {
                id: updates
                objectName: "settingsUpdates"
                visible: root.section === "general"
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: t["settings.updates"]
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
                        text: t["settings.checkForUpdates"]
                        tone: "secondary"
                        compact: true
                        enabled: root.settingsViewModel && !root.settingsViewModel.updateBusy
                            && root.settingsViewModel.updateState !== "unavailable"
                        onClicked: root.settingsViewModel.checkForUpdates()
                    }
                    GkButton {
                        objectName: "settingsUpdateNow"
                        text: t["settings.updateNow"]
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
                        text: t["settings.openRelease"]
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
                visible: root.section === "models" && root.settingsViewModel !== null
                Layout.fillWidth: true
                spacing: 10

                Label {
                    text: t["settings.autopilotModels"]
                    color: theme.text
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    Accessible.name: text
                }
                Label {
                    objectName: "settingsLadderSource"
                    text: t["settings.ladders"].replace("{source}",
                        root.settingsViewModel ? root.settingsViewModel.ladderSource : "")
                    textFormat: Text.PlainText
                    color: theme.dim
                    font.family: theme.mono
                    font.pixelSize: 10
                    Accessible.name: text
                }
                Repeater {
                    model: root.settingsViewModel ? root.settingsViewModel.modelNotices : []
                    delegate: Label {
                        required property var modelData
                        required property int index
                        objectName: "settingsModelNotice" + index
                        text: t[modelData.key].replace("{models}", modelData.models)
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                        color: modelData.key === "settings.skippedModels" ? theme.dim : theme.fail
                        font.pixelSize: 11
                        Accessible.name: text
                    }
                }
                Label {
                    objectName: "settingsCatalogError"
                    visible: root.settingsViewModel && root.settingsViewModel.catalogError !== ""
                    text: (root.settingsViewModel ? root.settingsViewModel.catalogError : "")
                        + t["settings.catalogHint"]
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
                    text: t["settings.reviewModels"]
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
                            text: t["settings.notInPlan"]
                            visible: !modelData.available
                            color: theme.fail
                            font.pixelSize: 11
                            Accessible.name: text
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewMoveUp" + index
                            text: t["settings.moveUp"]
                            property string accessibleLabel: t["settings.moveUpNamed"].replace("{name}", modelData.id)
                            enabled: index > 0
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("review", index, -1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewMoveDown" + index
                            text: t["settings.moveDown"]
                            property string accessibleLabel: t["settings.moveDownNamed"].replace("{name}", modelData.id)
                            enabled: index
                                < (root.settingsViewModel ? root.settingsViewModel.reviewModels.length - 1 : 0)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("review", index, 1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsReviewRemove" + index
                            text: t["settings.remove"]
                            property string accessibleLabel: t["settings.removeNamed"].replace("{name}", modelData.id)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.removeModel("review", index)
                        }
                    }
                }
                Label {
                    objectName: "settingsReviewAddLabel"
                    text: t["settings.addModel"]
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    color: theme.muted
                    font.pixelSize: 11
                    Accessible.name: text
                }
                GkComboBox {
                    objectName: "settingsReviewAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: t["settings.reviewModels"] + ": " + t["settings.addModel"]
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    model: root.settingsViewModel ? root.settingsViewModel.catalogModels : []
                    Accessible.name: accessibleLabel
                    onActivated: root.settingsViewModel.addModel("review", currentText)
                }

                Label {
                    text: t["settings.fixModels"]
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
                            text: t["settings.notInPlan"]
                            visible: !modelData.available
                            color: theme.fail
                            font.pixelSize: 11
                            Accessible.name: text
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerMoveUp" + index
                            text: t["settings.moveUp"]
                            property string accessibleLabel: t["settings.moveUpNamed"].replace("{name}", modelData.id)
                            enabled: index > 0
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("worker", index, -1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerMoveDown" + index
                            text: t["settings.moveDown"]
                            property string accessibleLabel: t["settings.moveDownNamed"].replace("{name}", modelData.id)
                            enabled: index
                                < (root.settingsViewModel ? root.settingsViewModel.workerModels.length - 1 : 0)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.moveModel("worker", index, 1)
                        }
                        GkButton {
                            tone: "secondary"
                            compact: true
                            objectName: "settingsWorkerRemove" + index
                            text: t["settings.remove"]
                            property string accessibleLabel: t["settings.removeNamed"].replace("{name}", modelData.id)
                            Accessible.name: accessibleLabel
                            onClicked: root.settingsViewModel.removeModel("worker", index)
                        }
                    }
                }
                Label {
                    objectName: "settingsWorkerAddLabel"
                    text: t["settings.addModel"]
                    visible: (root.settingsViewModel ? root.settingsViewModel.catalogModels : []).length > 0
                    color: theme.muted
                    font.pixelSize: 11
                    Accessible.name: text
                }
                GkComboBox {
                    objectName: "settingsWorkerAdd"
                    implicitContentWidthPolicy: ComboBox.WidestText
                    property string accessibleLabel: t["settings.fixModels"] + ": " + t["settings.addModel"]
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
                        text: t["settings.refresh"]
                        tone: "secondary"
                        compact: true
                        onClicked: root.settingsViewModel.refreshCatalog()
                    }
                    GkButton {
                        objectName: "settingsSaveLadders"
                        text: t["settings.save"]
                        tone: "primary"
                        compact: true
                        onClicked: root.settingsViewModel.save()
                    }
                    GkButton {
                        objectName: "settingsResetLadders"
                        text: t["settings.reset"]
                        tone: "ghost"
                        compact: true
                        onClicked: root.settingsViewModel.resetToConfig()
                    }
                }
            }
        }
    }

    Dialog {
        id: signOutDialog; objectName: "settingsSignOutDialog"; modal: true; standardButtons: Dialog.NoButton; title: t["settings.signOutTitle"]; width: 420
        parent: Overlay.overlay; anchors.centerIn: parent
        palette.window: theme.surface; palette.windowText: theme.text
        palette.text: theme.text; palette.button: theme.raised
        palette.buttonText: theme.text; palette.mid: theme.buttonLine
        palette.highlight: theme.accent; palette.highlightedText: theme.accentInk
        contentItem: Text {
            objectName: "settingsSignOutWarning"; Accessible.name: text; textFormat: Text.PlainText; wrapMode: Text.Wrap
            text: t["settings.signOutWarning"]; color: theme.text; font.pixelSize: 12
        }
        footer: RowLayout {
            spacing: 8; Item { Layout.fillWidth: true }
            GkButton { objectName: "settingsSignOutCancel"; text: t["reviews.cancel"]; tone: "ghost"; compact: true; onClicked: signOutDialog.close() }
            GkButton { objectName: "settingsSignOutConfirm"; text: t["settings.signOut"]; tone: "danger"; compact: true; onClicked: { if (root.settingsViewModel) root.settingsViewModel.signOut(); signOutDialog.close() } }
        }
    }
}
