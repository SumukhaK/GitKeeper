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
    property string engine: "opencode"; property string picked: ""
    readonly property var chosen: rows.find(function (e) { return e.name === root.engine }) || rows[0]
    readonly property bool refused: role === "worker" && chosen.reviewOnly === true
    readonly property bool currentTest: engine !== "opencode" && !refused && test.entry === engine + ":" + name.text.trim() && test.role === role
    readonly property bool passed: currentTest && test.state === "passed"
    readonly property var checks: {
        var ok = passed; var tampered = currentTest && test.state === "failed" && test.kind === "tampered"
        var all = [{ text: t["settings.addModel.replies"], mark: ok || tampered ? "✓" : "" }]
        if (role === "review") all.push({ text: t["settings.addModel.reviewWrite"], mark: ok ? "✓" : tampered ? "✗" : "" })
        all.push({ text: t["settings.addModel.testedWith"].replace("{label}", chosen.label).replace("{version}", test.version || chosen.version), mark: ok ? "✓" : "" }); return all
    }
    title: t["settings.addModel"]; focus: true; Theme { id: theme }
    onAboutToShow: { engine = "opencode"; picked = ""; name.text = "" }
    onOpened: segments.itemAt(0).forceActiveFocus(); onClosed: if (opener) opener.forceActiveFocus()

    contentItem: ColumnLayout {
        spacing: theme.space8
        RowLayout {
            Layout.fillWidth: true; Repeater { id: segments; model: root.rows
                GkButton {
                    required property var modelData; required property int index
                    objectName: "addModelSheetEngine" + index
                    text: modelData.label; compact: true
                    tone: root.engine === modelData.name ? "secondary" : "ghost"
                    enabled: modelData.state === "ready"
                    Accessible.role: Accessible.PageTab; Accessible.selected: root.engine === modelData.name
                    onClicked: root.engine = modelData.name
                }
            }
        }
        GkComboBox {
            id: catalog; objectName: "addModelSheetCatalog"; Layout.fillWidth: true
            visible: root.engine === "opencode"; implicitContentWidthPolicy: ComboBox.WidestText
            model: root.catalog; displayText: root.picked || t["settings.addModel"]
            Accessible.name: t["settings.addModel.name"] + ": " + displayText
            onActivated: root.picked = currentText
        }
        GkField {
            id: name; objectName: "addModelSheetName"; visible: root.engine !== "opencode" && !root.refused
            placeholderText: t["settings.addModel.name"]; Accessible.name: t["settings.addModel.name"]
        }
        GkButton {
            objectName: "addModelSheetTest"; text: t["settings.addModel.test"]; compact: true
            visible: root.engine !== "opencode" && !root.refused
            enabled: name.text.trim() !== "" && root.test.state !== "testing"
            onClicked: root.settingsViewModel.testModel(root.engine, name.text.trim(), root.role)
        }
        Label { objectName: "addModelSheetReviewOnly"; Layout.fillWidth: true
            visible: root.refused; text: t["settings.addModel.reviewOnly"].replace("{label}", root.chosen.label)
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text }
        Repeater {
            model: root.currentTest ? root.checks : []
            RowLayout {
                required property var modelData; required property int index
                objectName: "addModelSheetCheck" + index
                readonly property string mark: modelData.mark
                Label { objectName: "addModelSheetCheckMark" + index; text: modelData.mark
                    color: modelData.mark === "✗" ? theme.fail : theme.pass; Accessible.ignored: true }
                Label { objectName: "addModelSheetCheckText" + index; Layout.fillWidth: true
                    text: modelData.text; textFormat: Text.PlainText; wrapMode: Text.Wrap
                    color: theme.ink2; font.family: theme.sans; font.pixelSize: theme.fontCaption
                    Accessible.name: text }
            }
        }
        Label { objectName: "addModelSheetError"; Layout.fillWidth: true
            visible: root.currentTest && root.test.state === "failed"; text: root.test.error
            textFormat: Text.PlainText; wrapMode: Text.Wrap
            color: theme.fail; font.family: theme.sans; font.pixelSize: theme.fontCaption
            Accessible.name: text }
    }
    footer: RowLayout {
        spacing: theme.space8; Item { Layout.fillWidth: true }
        GkButton { objectName: "addModelSheetClose"; text: t["panel.close"]; tone: "ghost"
            onClicked: root.close() }
        GkButton { objectName: "addModelSheetAdd"
            text: root.role === "review" ? t["settings.addModel.addReview"] : t["settings.addModel.addWorker"]
            tone: "primary"; enabled: root.engine === "opencode" ? root.picked !== "" : root.passed
            onClicked: {
                if (root.engine === "opencode") root.settingsViewModel.addModel(root.role, root.picked)
                else root.settingsViewModel.addTestedModel(root.role)
                root.close()
            } }
    }
}
