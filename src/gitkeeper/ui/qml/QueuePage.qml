import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    property var queueViewModel
    property bool active: false
    property var builderCard: ({})
    readonly property string building: builderCard.state === "building" || builderCard.state === "stuck"
        ? builderCard.repository + "#" + builderCard.number : ""
    onBuildingChanged: if (queueViewModel) queueViewModel.setBuilding(building)
    property string held: ""  // the key of the task that Space picked up
    property int heldFrom: 0
    property string lostHeader: ""  // the repository whose header had the focus when the rows went
    // While dragging: the task, whether its whole repository moves, and the row it would land on.
    property var drag: null
    property point dragPoint  // where the pointer is, in the window
    readonly property bool usesEsc: rowMenu.visible || arrangeMenu.visible || held !== ""
    readonly property var t: i18n.strings
    readonly property bool grouped: !!queueViewModel && queueViewModel.mode === "grouped"
    readonly property var rows: queueViewModel ? queueViewModel.rows : []
    readonly property int total: queueViewModel ? queueViewModel.count : 0
    readonly property var allGroups: queueViewModel ? queueViewModel.groups : []
    readonly property var groups: allGroups.filter(group => group.count > 0)
    // Text, so that new counts don't make the chips again and lose the keyboard focus.
    readonly property string chipNames: allGroups.map(group => group.repository).join("\n")
    signal backRequested()

    function openIssue(task) {
        Qt.openUrlExternally("https://github.com/" + task.repository + "/issues/" + task.number)
    }
    function openMenu(row) {
        rowMenu.task = row.task
        rowMenu.popup(row, row.width - rowMenu.width, row.height)
    }

    // New rows make every row again: stay on the same task, or on the nearest when it is gone.
    onRowsChanged: {
        const at = list.currentIndex
        const old = list.model ? list.model[at] : null
        const key = held || (old ? old.key : "")
        const now = rows.findIndex(row => row.key === key)
        if (now < 0) held = ""
        const top = list.contentY
        list.model = rows
        list.currentIndex = Math.max(0, now < 0 ? Math.min(at, rows.length - 1) : now)
        if (now === at) {  // nothing moved, so the list must not scroll
            list.forceLayout()
            list.contentY = top
            list.returnToBounds()
        }
        if (list.activeFocus && lostHeader) focusHeader(lostHeader)
        lostHeader = ""
    }
    // Every change of the order goes through here: say it, show it, stay on the same task.
    function change(edit) {
        edit()
        list.Accessible.announce(queueViewModel.announcement)
        toast.show(queueViewModel.lastMove)
    }
    function move(how) {
        change(() => queueViewModel[how](held || list.currentItem.row.task.key))
    }
    function undo() {
        held = ""
        change(() => queueViewModel.undo())
    }
    function moveGroup(repository, key) {
        const at = groups.findIndex(group => group.repository === repository)
        const to = ({ [Qt.Key_Up]: at - 1, [Qt.Key_Down]: at + 1,
                      [Qt.Key_Home]: 0, [Qt.Key_End]: groups.length - 1 })[key]
        if (!groups[to]) return
        change(() => queueViewModel.moveGroup(repository, to))
        focusHeader(repository)
    }
    function focusHeader(repository) {
        const first = grouped ? rows.findIndex(row => row.repository === repository) : -1
        if (first < 0) return
        list.positionViewAtIndex(first, ListView.Contain)
        list.itemAtIndex(first).header.forceActiveFocus()
    }
    function pickUpOrDrop(task) {
        held = held ? "" : task.key
        heldFrom = task.position - 1
        if (held) list.Accessible.announce(t["queuePage.pickedUp"])
    }

    function isDragged(row) {
        return !!drag && (drag.whole ? row.repository === drag.task.repository : row.key === drag.task.key)
    }
    function dragTo(task, whole, scenePoint) {
        const at = list.mapFromItem(null, scenePoint)
        held = ""
        dragPoint = scenePoint
        drag = { task: task, whole: whole, to: -1 }
        if (!list.contains(at)) return
        const under = list.indexAt(1, at.y + list.contentY)
        let to = under < 0 ? rows.length - 1 : under  // below the rows is the end
        const other = rows[to].repository
        if (isDragged(rows[to]) || (grouped && !whole && other !== task.repository)) return
        const down = rows[to].position > task.position
        if (whole) to = down ? rows.map(row => row.repository).lastIndexOf(other)
                             : rows.findIndex(row => row.repository === other)
        drag = { task: task, whole: whole, to: to, down: down }
    }
    // How far a drag held near an edge of the list moves it in one step: up is negative.
    function edgeStep() {
        const at = list.mapFromItem(null, dragPoint)
        if (!list.contains(at)) return 0
        const above = 40 - at.y, below = 40 - (list.height - at.y)
        return above > 0 ? -Math.ceil(above * 0.4) : below > 0 ? Math.ceil(below * 0.4) : 0
    }
    function scrollAtEdge() {
        const step = edgeStep(), y = list.contentY
        const end = list.originY + list.contentHeight - list.footerItem.height - list.height
        const to = step < 0 ? Math.max(list.originY, y + step) : Math.min(end, y + step)
        if (step === 0 || (to - y) * step <= 0) return  // already at the first or the last row
        list.contentY = to
        dragTo(drag.task, drag.whole, dragPoint)
    }
    function drop() {
        const { task, whole, to } = drag || { to: -1 }
        drag = null
        if (to < 0) return
        const place = whole ? groups.findIndex(group => group.repository === rows[to].repository)
                            : rows[to].position - 1
        list.currentIndex = rows.findIndex(row => row.key === task.key)
        change(() => whole ? queueViewModel.moveGroup(task.repository, place)
                           : queueViewModel.moveTo(task.key, place))
        list.forceActiveFocus()
    }

    onActiveChanged: {
        held = ""
        drag = null
        if (active) list.forceActiveFocus()
        if (queueViewModel) active ? queueViewModel.refresh() : queueViewModel.markSeen()
    }
    spacing: theme.space12
    Theme { id: theme }

    component Caption: Label {
        color: theme.ink2; elide: Text.ElideRight
        font.family: theme.sans; font.pixelSize: theme.fontBody
    }
    component BarButton: GkButton { Layout.preferredHeight: 32; Accessible.name: text }

    RowLayout {
        spacing: theme.space12
        BarButton {
            objectName: "queueBack"; text: t["queuePage.back"]
            onClicked: root.backRequested()
        }
        Caption {
            text: t["queuePage.title"]; Accessible.role: Accessible.Heading
            color: theme.ink; font.pixelSize: theme.fontTitle; font.weight: Font.DemiBold
        }
        Caption {
            objectName: "queueSubtitle"
            Layout.fillWidth: true
            text: root.queueViewModel?.loading ? t["queuePage.loading"]
                : t[root.groups.length > 1 ? "queuePage.waitingIn" : "queuePage.waiting"]
                .replace("{n}", root.total).replace("{repositories}", root.groups.length)
        }
        Caption {
            objectName: "queueNotice"
            text: root.queueViewModel ? root.queueViewModel.notice : ""
            font.pixelSize: theme.fontCaption
        }
        BarButton {
            objectName: "queueRefresh"; text: t["quota.refresh"]
            enabled: !!root.queueViewModel && !root.queueViewModel.loading
            onClicked: root.queueViewModel.refresh()
        }
    }

    GridLayout {
        objectName: "queueBar"
        // In a narrow window the repositories have the second row to themselves.
        readonly property bool narrow: root.width < 800
        columnSpacing: theme.space4; rowSpacing: theme.space4
        Repeater {
            model: ["mixed", "grouped"]
            BarButton {
                required property string modelData
                required property int index
                Layout.row: 0; Layout.column: index
                readonly property bool current: root.grouped === (modelData === "grouped")
                objectName: "queueMode_" + modelData
                text: t["queuePage." + modelData]
                tone: current ? "secondary" : "ghost"
                Accessible.role: Accessible.RadioButton; Accessible.checked: current
                onClicked: root.queueViewModel.setMode(modelData)
            }
        }
        Item { Layout.row: 0; Layout.column: 2; Layout.fillWidth: true; visible: parent.narrow }
        Flow {
            Layout.row: parent.narrow ? 1 : 0; Layout.column: parent.narrow ? 0 : 2
            Layout.columnSpan: parent.narrow ? 5 : 1
            Layout.fillWidth: true; Layout.leftMargin: parent.narrow ? 0 : theme.space12
            spacing: theme.space4
            Repeater {
                model: root.chipNames ? root.chipNames.split("\n") : []
                AbstractButton {
                    id: chip
                    required property string modelData
                    readonly property var group: root.allGroups.find(g => g.repository === modelData)
                    objectName: "queueChip" + modelData
                    checkable: true; checked: group.shown
                    height: 32; leftPadding: theme.space4; rightPadding: theme.space8
                    opacity: group.shown ? 1 : 0.55
                    text: group.name
                    Accessible.role: Accessible.CheckBox; Accessible.checked: group.shown
                    Accessible.name: t["queuePage.show"].replace("{repository}", text)
                    onClicked: root.queueViewModel.toggleRepository(modelData)
                    contentItem: Row {
                        spacing: theme.space8
                        Seal {
                            letters: chip.group.seal; place: chip.group.hue; size: 24
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Caption {
                            text: chip.text; anchors.verticalCenter: parent.verticalCenter
                            font.strikeout: !chip.group.shown
                        }
                    }
                    background: Rectangle {
                        color: "transparent"; radius: theme.radiusControl
                        border.width: chip.visualFocus ? 2 : 0; border.color: theme.ink
                    }
                }
            }
        }
        TextField {
            id: filter
            objectName: "queueFilter"
            Layout.row: 0; Layout.column: 3
            Layout.preferredWidth: 190; Layout.preferredHeight: 32
            placeholderText: t["queuePage.filter"]; Accessible.name: placeholderText
            color: theme.ink; placeholderTextColor: theme.ink2
            font.family: theme.sans; font.pixelSize: theme.fontCaption
            onTextEdited: root.queueViewModel.setFilter(text)
            background: Rectangle {
                radius: theme.radiusControl; color: theme.canvas
                border.width: parent.activeFocus ? 2 : 1
                border.color: parent.activeFocus ? theme.ink : theme.controlLine
            }
        }
        BarButton {
            Layout.row: 0; Layout.column: 4
            objectName: "queueArrange"; text: t["queuePage.arrange"]
            onClicked: {
                root.held = ""
                arrangeMenu.popup(this, width - arrangeMenu.width, height + theme.space4)
            }
        }
    }

    QueueNowRow {
        Layout.fillWidth: true
        visible: root.building !== ""
        card: root.builderCard
        hue: root.allGroups.filter(g => g.repository === card.repository).map(g => g.hue)[0] || 0
    }

    Loader {
        Layout.fillWidth: true
        active: !!root.queueViewModel; visible: !!item && item.needed
        sourceComponent: QueueStates { model: root.queueViewModel; building: root.building !== "" }
    }

    Shortcut {
        sequence: "Ctrl+F"
        enabled: root.active
        onActivated: filter.forceActiveFocus()
    }
    Shortcut {
        sequences: [StandardKey.Undo]
        enabled: root.active && !filter.activeFocus
        onActivated: root.undo()
    }
    Shortcut {
        sequence: "Esc"
        enabled: root.held !== ""
        onActivated: {
            root.change(() => root.queueViewModel.moveTo(root.held, root.heldFrom))
            root.held = ""
        }
    }

    GkMenu {
        id: arrangeMenu
        objectName: "queueArrangeMenu"
        Repeater {
            model: ["oldest", "take_turns", "by_repository", "ready_first"]
            GkMenu.Entry {
                required property string modelData
                objectName: "queueArrange_" + modelData
                text: t["queuePage.arrange." + modelData]
                onTriggered: root.change(() => root.queueViewModel.arrange(modelData))
            }
        }
    }
    GkMenu {
        id: rowMenu
        objectName: "queueMenu"
        onClosed: if (root.active) list.forceActiveFocus()  // a move redraws the row that had it
        property var task
        GkMenu.Entry {
            objectName: "queueMenuOpen"
            text: t["queuePage.open"]
            onTriggered: root.openIssue(rowMenu.task)
        }
        GkMenu.Entry {
            objectName: "queueMenuCopy"
            text: t["reviews.action.workerPrompt"]
            onTriggered: root.queueViewModel.copyPrompt(rowMenu.task.repository, rowMenu.task.number)
        }
        Repeater {
            model: ["moveToTop", "moveUp", "moveDown", "moveToBottom"]
            GkMenu.Entry {
                required property string modelData
                objectName: "queueMenu_" + modelData
                text: t["queuePage." + modelData]
                onTriggered: root.move(modelData)
            }
        }
    }

    ListView {
        id: list
        objectName: "queueList"
        activeFocusOnTab: true; highlightMoveDuration: 0
        Keys.onPressed: event => {
            if (!currentItem || !currentItem.row.activeFocus) return
            const how = ({ [Qt.Key_Up]: "moveUp", [Qt.Key_Down]: "moveDown",
                           [Qt.Key_Home]: "moveToTop", [Qt.Key_End]: "moveToBottom" })[event.key]
            if (how && (root.held || (event.modifiers & Qt.AltModifier))) root.move(how)
            else if (event.key === Qt.Key_Space) root.pickUpOrDrop(currentItem.row.task)
            else if (event.key === Qt.Key_Menu) root.openMenu(currentItem.row)
            else if (event.key === Qt.Key_Home) currentIndex = 0
            else if (event.key === Qt.Key_End) currentIndex = count - 1
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                root.openIssue(currentItem.row.task)
            else return
            event.accepted = true
        }
        Layout.fillWidth: true; Layout.fillHeight: true
        clip: true; boundsBehavior: Flickable.StopAtBounds
        onModelChanged: root.drag = null
        // A row that goes out of view would be destroyed, and the drag that started on it too.
        cacheBuffer: root.drag ? 1000000 : 320
        Accessible.role: Accessible.List; Accessible.name: t["queuePage.title"]
        ScrollBar.vertical: ScrollBar {}
        delegate: FocusScope {
            id: entry
            readonly property alias row: queueRow
            readonly property alias header: header
            required property var modelData
            required property int index
            readonly property bool startsGroup: root.grouped
                && (index === 0 || list.model[index - 1].repository !== modelData.repository)
            width: ListView.view.width
            implicitHeight: queueRow.y + queueRow.height
            opacity: root.isDragged(modelData) ? 0.35 : 1
            RowLayout {
                id: header
                objectName: "queueGroup" + entry.modelData.repository
                visible: entry.startsGroup
                activeFocusOnTab: true
                Accessible.role: Accessible.Heading; Accessible.name: entry.modelData.name
                Accessible.focusable: true
                Component.onDestruction: if (activeFocus) root.lostHeader = entry.modelData.repository
                Keys.onPressed: event => {
                    if (!(event.modifiers & Qt.AltModifier)) return
                    root.moveGroup(entry.modelData.repository, event.key)
                    event.accepted = true
                }
                height: 44; spacing: theme.space12
                DragGrip {
                    objectName: "queueGrip" + entry.modelData.repository
                    Layout.leftMargin: theme.space12
                    onDragged: at => root.dragTo(entry.modelData, true, at)
                    onDropped: root.drop()
                    onCanceled: root.drag = null
                }
                Seal { letters: entry.modelData.seal; place: entry.modelData.hue; size: 24 }
                Caption {
                    text: entry.modelData.name; color: theme.ink; font.weight: Font.DemiBold
                    font.underline: header.activeFocus
                }
                Caption {
                    text: root.groups.filter(g => g.repository === entry.modelData.repository).map(g => g.count).join()
                    font.pixelSize: theme.fontCaption
                }
            }
            QueueRow {
                id: queueRow
                y: entry.startsGroup ? header.height : 0
                width: parent.width; focus: true
                task: entry.modelData; total: root.total; held: root.held === task.key
                grip.onDragged: at => root.dragTo(entry.modelData, false, at)
                grip.onDropped: root.drop()
                grip.onCanceled: root.drag = null
                // Windows turns Shift+F10 into this request; the key itself never arrives.
                ContextMenu.onRequested: moreRequested()
                onMoreRequested: {
                    root.held = ""
                    list.currentIndex = entry.index
                    list.forceActiveFocus()
                    root.openMenu(queueRow)
                }
            }
        }
        footer: Column {
            id: parked
            readonly property var issues: root.queueViewModel ? root.queueViewModel.parked : []
            property bool expanded: false
            width: ListView.view.width
            padding: 4  // the list clips, and a button's focus ring is 4 px outside it
            visible: issues.length > 0
            BarButton {
                objectName: "queueParked"; tone: "ghost"
                height: 32
                text: t[parked.issues.length === 1 ? "queuePage.parkedOne" : "queuePage.parked"]
                    .replace("{n}", parked.issues.length)
                Accessible.expandable: true; Accessible.expanded: parked.expanded
                onClicked: parked.expanded = !parked.expanded
            }
            Repeater {
                model: parked.expanded ? parked.issues : []
                Caption {
                    required property var modelData
                    objectName: "queueParkedIssue"
                    width: parked.width - 2 * parked.padding; leftPadding: theme.space12; topPadding: theme.space4
                    textFormat: Text.PlainText; font.pixelSize: theme.fontCaption
                    text: modelData.name + " · #" + modelData.number + " · " + modelData.title
                }
            }
        }
    }

    Rectangle {
        readonly property int to: root.drag ? root.drag.to : -1
        readonly property var there: to < 0 ? null : list.itemAtIndex(to)
        objectName: "queueDropLine"
        parent: list.contentItem; z: 1
        visible: !!there
        width: list.width; height: 2; color: theme.ink
        y: !there ? 0 : root.drag.down ? there.y + there.height - 2
            : there.y + (root.drag.whole ? 0 : there.row.y)
    }

    Timer {
        interval: 16; repeat: true
        running: !!root.drag
        onTriggered: root.scrollAtEdge()
    }

    QueueToast {
        id: toast
        parent: list; z: 2
        anchors { bottom: parent.bottom; bottomMargin: theme.space12; horizontalCenter: parent.horizontalCenter }
        onUndoRequested: root.undo()
    }
}
