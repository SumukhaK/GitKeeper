import QtQuick

// The Kitsunes of the other active repositories. They sleep at the bottom of the activity panel and only move when
// one of them comes, goes or gets up. The one who is up belongs to `host`, and so does the clock.
Item {
    id: root
    required property var host
    property var sleepers: [] // { repository, x, y, arriving, leaving }: milliseconds into the smoke, or -1
    property var home: null // who was here at the last look, asleep or up
    property int seenNow: 0; property var blocks: [] // what is on the page
    readonly property real size: 0.6
    readonly property int change: host.change
    Accessible.ignored: true

    function clamp(value) { return Math.max(0, Math.min(1, value)) }
    function box(sleeper) { return Qt.rect(sleeper.x, sleeper.y, 96 * size, 91 * size) }
    // Whoever is about to change places lifts her head, and lays it down again in the other one's bed.
    function waking(name) {
        if (change < 0) return 0
        return change < 750 ? (name === host.repository ? clamp(change / 350) : 0) : name === host.previous ? clamp((1800 - change) / 550) : 0
    }
    function presence(sleeper) {
        if (sleeper.arriving >= 0) return clamp((sleeper.arriving - 120) / 400)
        if (sleeper.leaving >= 0) return clamp((450 - sleeper.leaving) / 350)
        if (change < 0) return 1
        return change < 750 ? (sleeper.repository === host.repository ? clamp((750 - change) / 400) : 1)
            : sleeper.repository === host.previous ? clamp((change - 750) / 500) : 1
    }
    function bed(taken, x, kept) {
        // Where one more can lie, as near to x as it goes: beside the others and clear of every text, button and the
        // one who is up. She in turn keeps clear of the beds that are there, and never pushes a sleeping one aside.
        var panel = host.activityPanel; if (!panel) return null
        var width = 96 * size, height = 91 * size, y = host.panelBottom() - height, left = host.panelLeft()
        if (y < host.panelTop()) return null
        var spans = [{ start: left, end: left + panel.width - width }], near = blocks.concat(
            taken, kept ? [] : [host.bodyBox, host.tailBox]).filter(block => host.verticalOverlap(y, height, block))
        x = Math.max(left, Math.min(spans[0].end, x))
        if (!near.some(block => x < block.x + block.width && x + width > block.x)) return { x: x, y: y }
        for (var block of near) spans = host.cutSpans(spans, block.x - width - 4, block.x + block.width + 4)
        var span = host.nearestSpan(spans, x)
        return span && { x: Math.max(span.start, Math.min(span.end, x)), y: y }
    }
    function copied(list) { return list.map(sleeper => Object.assign({}, sleeper)) } // new objects, or no binding looks again
    function look(around) {
        blocks = around || host.obstacles(false, true)
        var names = host.kitsunes.map(kitsune => kitsune.repository); if (!names.length) return
        var up = host.shownRepository, next = names[0], quiet = !host.canAnimate || home === null, here = home || names
        // The next one comes in smoke if she was not at home yet; the one before goes in smoke if she does not stay.
        if (change < 750) { host.arriving = !here.includes(next); host.leaving = !names.includes(up) }
        // While the one who is up runs about in the panel, nobody gets a new bed there.
        var busy = !quiet && ["climb", "climbEscape", "butterfly", "crouch", "pounce", "peek"].includes(host.activity)
        var kept = [], taken = [], left = sleepers.find(sleeper => sleeper.repository === up)
        for (var sleeper of sleepers) {
            var name = sleeper.repository
            if (name === up) continue
            if (!names.includes(name)) {
                if (quiet || sleeper.leaving >= 680) continue
                if (sleeper.leaving < 0) { sleeper.arriving = -1; sleeper.leaving = 0 }
            } else {
                sleeper.leaving = -1
                var spot = bed(taken, sleeper.x, true)
                if (!spot) continue
                sleeper.x = spot.x; sleeper.y = spot.y; if (quiet) sleeper.arriving = -1
            }
            kept.push(sleeper); taken.push(box(sleeper))
        }
        var waiting = []
        for (name of names) {
            if (name === up || kept.some(sleeper => sleeper.repository === name)) continue
            if (name === next && change < 750 && !quiet) continue // she comes up, not to bed
            spot = busy ? null : bed(taken, left ? left.x : host.width)
            if (busy) waiting.push(name)
            if (!spot) continue
            sleeper = { repository: name, x: spot.x, y: spot.y, leaving: -1, arriving: quiet || here.includes(name) ? -1 : 0 }
            kept.push(sleeper); taken.push(box(sleeper))
        }
        home = names.filter(name => here.includes(name) || name === up || name !== next && !waiting.includes(name))
        sleepers = copied(kept); host.others = taken
    }
    function advance(milliseconds) {
        var smoking = false
        for (var sleeper of sleepers) for (var kind of ["arriving", "leaving"]) if (sleeper[kind] >= 0) {
            smoking = true; sleeper[kind] += milliseconds
            if (kind === "arriving" && sleeper.arriving >= 760) sleeper.arriving = -1
        }
        if (sleepers.some(sleeper => sleeper.leaving >= 680)) look()
        else if (smoking) sleepers = copied(sleepers)
    }
    Connections {
        target: root.host
        function onNowChanged() {
            var passed = root.host.now - root.seenNow; root.seenNow = root.host.now
            if (passed > 0 && root.host.canAnimate) root.advance(passed)
        }
        function onAroundChanged() { root.look(root.host.around) }
        function onKitsunesChanged() { root.look(); Qt.callLater(root.look) } // again when the page has its new texts
        function onRepositoryChanged() { Qt.callLater(root.look) }
        function onShownRepositoryChanged() { root.look() }
        function onCanAnimateChanged() { root.look() }
    }
    onWidthChanged: Qt.callLater(look); onHeightChanged: Qt.callLater(look)
    Component.onCompleted: look()
    Repeater {
        model: root.sleepers.length
        Item {
            id: bedside
            required property int index
            readonly property var sleeper: root.sleepers[index] || { repository: "", x: 0, y: 0, arriving: -1, leaving: -1 }
            x: sleeper.x; y: sleeper.y; width: 96; height: 91; scale: root.size; transformOrigin: Item.TopLeft
            Item {
                anchors.fill: parent; opacity: root.presence(bedside.sleeper); layer.enabled: opacity < 1 || GraphicsInfo.api !== GraphicsInfo.Software; layer.smooth: true
                Kitsune {
                    objectName: "sleepingKitsune"
                    pose: "sleep"; motionEnabled: false; active: false; externalClock: true
                    colour: root.host.colours[bedside.sleeper.repository] || 0
                    tails: root.host.repositoryTails[bedside.sleeper.repository] || 1
                    waking: root.waking(bedside.sleeper.repository)
                }
            }
            KitsuneSmoke {
                objectName: "kitsuneSmoke"; y: 10 // she lies low
                progress: bedside.sleeper.arriving >= 0 ? bedside.sleeper.arriving / 760 : bedside.sleeper.leaving / 680
            }
        }
    }
    KitsuneSmoke {
        objectName: "kitsuneSmoke"
        x: root.host.foxX; y: root.host.foxY; scale: root.host.drawnScale; transformOrigin: Item.TopLeft
        progress: root.change < 0 ? 0 : root.change < 750 ? (root.host.leaving ? root.change / 680 : 0)
            : root.host.arriving ? (root.change - 750) / 760 : 0
    }
}
