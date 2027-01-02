import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

// Pick an engine, then a catalog model or a typed model that passed its test.
GkDialog {
    id: root
    objectName: "addModelSheet"
    property var settingsViewModel: null; property string role: "review"
    property var catalog: []; property Item opener: null
    readonly property var t: i18n.strings; readonly property var test: settingsViewModel ? settingsViewModel.testState : ({})
    readonly property var rows: {
        var known = settingsViewModel ? settingsViewModel.engines : []; var found = known.filter(function (e) { return e.name !== "opencode" })
        found.unshift(known.find(function (e) { return e.name === "opencode" }) || ({ name: "opencode", label: "OpenCode", state: "ready", version: "", error: "" })); return found
    }
    // What the list of this role doesn't hold yet.
    readonly property var choices: {
        var rows = !settingsViewModel ? [] : role === "review" ? settingsViewModel.reviewModels : settingsViewModel.workerModels
        return root.catalog.filter(function (m) { return !rows.some(function (row) { return row.id === m }) })
    }
    property string engine: "opencode"; property string picked: ""
    readonly property var chosen: rows.find(function (e) { return e.name === root.engine }) || rows[0]
    readonly property bool refused: role === "worker" && chosen.reviewOnly === true
    readonly property bool currentTest: engine !== "opencode" && !refused && test.entry === engine + ":" + name.text.trim() && test.role === role
    readonly property bool passed: currentTest && test.state === "passed"
    readonly property var checks: {
        var ok = passed; var tampered = currentTest && test.state === "failed" && test.kind === "tampered"
        var all = [{ text: t["settings.addModel.replies"], mark: ok || tampered ? "✓" : "–" }]
        if (role === "review") all.push({ text: t["settings.addModel.reviewWrite"], mark: ok ? "✓" : tampered ? "✗" : "–" })
        all.push({ text: t["settings.addModel.testedWith"].replace("{label}", chosen.label).replace("{version}", test.version || chosen.version), mark: ok ? "✓" : "–" }); return all
    }
    readonly property var markInks: ({ "✓": theme.pass, "✗": theme.fail, "–": theme.ink3 })
    readonly property string note: refused ? t["settings.addModel.reviewOnly"].replace("{label}", chosen.label)
        : engine !== "opencode" ? t["settings.addModel.testHint"].replace("{label}", chosen.label)
        : root.catalog.length === 0 ? t["settings.addModel.empty"] : ""
    title: t["settings.addModel"]; focus: true; Theme { id: theme }
    onAboutToShow: { engine = "opencode"; picked = ""; name.text = ""; catalog.currentIndex = -1 }
    onOpened: segments.itemAt(0).forceActiveFocus(); onClosed: if (opener) opener.forceActiveFocus()

    contentHeight: Math.max(124, contentItem.implicitHeight)  // The same for every engine.
    contentItem: ColumnLayout {
        spacing: theme.space8
        RowLayout {
            Layout.fillWidth: true; Layout.bottomMargin: 4; Repeater { id: segments; model: root.rows
                GkButton {
                    required property var modelData; required property int index
                    objectName: "addModelSheetEngine" + index
                    text: modelData.label + (root.role === "worker" && modelData.reviewOnly === true
                        ? " · " + t["settings.addModel.reviewTag"] : "")
                    compact: true
                    tone: root.engine === modelData.name ? "secondary" : "ghost"
                    enabled: modelData.state === "ready"
                    Accessible.role: Accessible.PageTab; Accessible.selected: root.engine === modelData.name
                    onClicked: root.engine = modelData.name
                }
            }
        }
        GkComboBox {
            id: catalog; objectName: "addModelSheetCatalog"; Layout.fillWidth: true
            visible: root.engine === "opencode" && root.catalog.length > 0
            font.pixelSize: 13
            model: root.choices; displayText: root.picked || t["settings.addModel.choose"]
            Accessible.name: t["settings.addModel.name"] + ": " + displayText
            onActivated: root.picked = currentText
            contentItem: Text {
                leftPadding: 11; text: catalog.displayText; textFormat: Text.PlainText
                color: theme.ink; font: catalog.font; elide: Text.ElideMiddle
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                implicitHeight: 36; radius: theme.radiusSmall; color: theme.inset
                border.width: 1; border.color: catalog.hovered ? theme.controlLine : theme.hairlineSoft
            }
            onModelChanged: currentIndex = root.choices.indexOf(root.picked)
        }
        RowLayout {
            visible: root.engine !== "opencode" && !root.refused; spacing: theme.space8
            GkField {
                id: name; objectName: "addModelSheetName"; font.pixelSize: 13
                placeholderText: t["settings.addModel.name"]; Accessible.name: t["settings.addModel.name"]
            }
            GkButton {
                readonly property bool busy: root.test.state === "testing"
                objectName: "addModelSheetTest"
                text: busy ? t["settings.addModel.testing"] : t["settings.addModel.test"]
                enabled: name.text.trim() !== "" && !busy
                onClicked: root.settingsViewModel.testModel(root.engine, name.text.trim(), root.role)
            }
        }
        Label { objectName: "addModelSheetNote"; Layout.fillWidth: true
            visible: text !== "" && !root.currentTest; text: root.note
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text }
        GkButton {
            objectName: "addModelSheetInstead"; text: t["settings.addModel.instead"]; compact: true
            visible: root.refused
            onClicked: { root.role = "review"; name.forceActiveFocus() }
        }
        Repeater {
            model: root.currentTest ? root.checks : []
            RowLayout {
                required property var modelData; required property int index
                objectName: "addModelSheetCheck" + index; spacing: theme.space8
                readonly property string mark: modelData.mark
                Label { objectName: "addModelSheetCheckMark" + index; text: modelData.mark
                    Layout.preferredWidth: 12; horizontalAlignment: Text.AlignHCenter
                    color: root.markInks[modelData.mark]; Accessible.ignored: true }
                Label { objectName: "addModelSheetCheckText" + index; Layout.fillWidth: true
                    text: modelData.text; textFormat: Text.PlainText; wrapMode: Text.Wrap
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
                    Accessible.name: modelData.mark + " " + text }
            }
        }
        Label { objectName: "addModelSheetError"; Layout.fillWidth: true
            visible: root.currentTest && root.test.state === "failed"; text: root.test.error ?? ""
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.fail; font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text }
        Item { Layout.fillHeight: true }
    }
    actions: [
        GkButton { objectName: "addModelSheetClose"; text: t["reviews.cancel"]
            onClicked: root.close() },
        GkButton { objectName: "addModelSheetAdd"; visible: !root.refused
            text: t["settings.addModel.add"].replace("{list}",
                root.role === "review" ? t["settings.reviewModels"] : t["settings.fixModels"])
            tone: "primary"; enabled: root.engine === "opencode" ? root.picked !== "" : root.passed
            onClicked: {
                if (root.engine === "opencode") root.settingsViewModel.addModel(root.role, root.picked)
                else root.settingsViewModel.addTestedModel(root.role)
                root.close()
            } }
    ]
}
