import QtQuick

Item {
    id: root
    property Item builderCard: null
    property Item reviewerCard: null
    property var obstacleRoot: null
    property var randomSource: Math.random
    property bool active: true
    property bool motionEnabled: true
    property bool clockEnabled: true
    property int now: 0
    property int handledNow: 0
    property string activity: ""
    property var card: null
    property var strollSpan: null
    property int perchRemaining: 0
    property real foxX: 0
    property real foxY: 0
    property int foxFacing: 1
    readonly property real foxScale: 0.8
    readonly property real drawnScale: activity === "rest" && card === null ? 0.6 : foxScale
    // The walking tail reaches 37 px beyond the 96 px sprite in either direction.
    readonly property real bodyInset: 37 * foxScale
    readonly property real bodyWidth: 170 * foxScale
    readonly property real footOffset: 77 * foxScale
    readonly property real walkSpeed: 19 / (0.84 * 0.62) * foxScale
    readonly property bool canAnimate: active && motionEnabled && visible
        && Window.visibility !== Window.Minimized && Window.visibility !== Window.Hidden
    readonly property string foxPose: ({ "perch": "perch", "stroll": "walk" })[activity] || "sit"
    readonly property rect bodyBox: activity === "perch"
        ? Qt.rect(foxX, foxY, 96 * foxScale, footOffset)
        : Qt.rect(foxX - 37 * drawnScale, foxY, 170 * drawnScale, 77 * drawnScale)
    readonly property rect tailBox: activity === "perch"
        ? Qt.rect(foxX + (foxFacing > 0 ? 22 : 55) * foxScale,
        foxY + 70 * foxScale, 18 * foxScale, 57 * foxScale) : Qt.rect(0, 0, 0, 0)
    Accessible.ignored: true

    function cardLeft(card) { return card.mapToItem(root, 0, 0).x }
    function cardTop(card) { return card.mapToItem(root, 0, 0).y }
    function cardRight(card) { return cardLeft(card) + card.width }
    function verticalOverlap(y, height, block) { return y < block.y + block.height && y + height > block.y }
    function obstacles() {
        var found = []
        function visit(item) {
            if (item !== obstacleRoot && (!item.visible || item.opacity === 0)) return
            var mark = item.objectName.endsWith("Dot") || item.objectName.endsWith("Ring")
            var words = item.text !== undefined && (item.text !== "" || item.pressed !== undefined)
            if (item !== root && (mark || words)) {
                var point = item.mapToItem(root, 0, 0)
                var width = item.width
                if (item.text !== undefined && item.text !== "" && item.pressed === undefined
                        && item.contentWidth !== undefined && item.horizontalAlignment === Text.AlignLeft)
                    width = Math.min(width, item.contentWidth)
                found.push(Qt.rect(point.x, point.y, width, item.height))
            }
            for (var i = 0; i < item.children.length; ++i) visit(item.children[i])
        }
        if (obstacleRoot) visit(obstacleRoot)
        return found
    }
    function cutSpans(spans, left, right) {
        var kept = []
        for (var span of spans) {
            if (right <= span.start || left >= span.end) kept.push(span)
            else {
                if (span.start < left) kept.push({ start: span.start, end: Math.min(left, span.end) })
                if (span.end > right) kept.push({ start: Math.max(right, span.start), end: span.end })
            }
        }
        return kept
    }
    function freeSpans(card, perched) {
        if (!card) return []
        var offset = perched ? 0 : -bodyInset
        var width = perched ? 96 * foxScale : bodyWidth
        var y = cardTop(card) - footOffset
        var spans = [{ start: cardLeft(card) - offset, end: cardRight(card) - width - offset }]
        var tailOffset = (card === builderCard ? 22 : 55) * foxScale
        for (var block of obstacles()) {
            if (verticalOverlap(y, footOffset, block))
                spans = cutSpans(spans, block.x - offset - width, block.x + block.width - offset)
            if (perched && verticalOverlap(y + 70 * foxScale, 57 * foxScale, block)) {
                var tailX = block.x - tailOffset
                spans = cutSpans(spans, tailX - 18 * foxScale, tailX + block.width)
            }
        }
        return spans
    }
    function randomPlace(card) {
        var spans = freeSpans(card, true)
        if (spans.length === 0) return null
        var pick = randomSource() * spans.length
        var span = spans[Math.floor(pick)]
        return span.start + (span.end - span.start) * (pick % 1)
    }
    function startPerch(preferred, fallback) {
        var chosen = preferred || (activity === "stroll" && card ? card
            : randomSource() < 0.5 ? builderCard : reviewerCard)
        var x = randomPlace(chosen)
        if (x === null && !fallback)
            return startPerch(chosen === builderCard ? reviewerCard : builderCard, true)
        if (x === null) return startStroll()
        activity = "perch"
        card = chosen
        foxX = x
        foxY = cardTop(chosen) - footOffset
        foxFacing = chosen === builderCard ? 1 : -1
        perchRemaining = 5000 + Math.floor(randomSource() * 15001)
    }
    function startStroll(preferred) {
        var chosen = preferred || (activity === "perch" && card ? card : builderCard)
        var spans = freeSpans(chosen, false)
        if (spans.length === 0 && chosen !== reviewerCard) {
            chosen = reviewerCard
            spans = freeSpans(chosen, false)
        }
        if (spans.length === 0) {
            activity = "rest"
            card = null
            foxX = 37 * drawnScale
            foxY = 0
            foxFacing = 1
            return
        }
        foxFacing = chosen === builderCard ? 1 : -1
        strollSpan = spans[foxFacing > 0 ? spans.length - 1 : 0]
        card = chosen
        foxX = foxFacing > 0 ? strollSpan.start : strollSpan.end
        foxY = cardTop(chosen) - footOffset
        activity = "stroll"
    }
    function chooseActivity() {
        if (!canAnimate) return rest()
        var next = randomSource() < 0.5 ? "stroll" : "perch"
        if (next === activity) next = next === "stroll" ? "perch" : "stroll"
        next === "perch" ? startPerch() : startStroll()
    }
    function rest() {
        startStroll()
        activity = "rest"
    }
    function advance(milliseconds) {
        if (activity === "perch") {
            perchRemaining -= milliseconds
            if (perchRemaining <= 0) chooseActivity()
            return
        }
        if (activity !== "stroll") return
        var target = foxFacing > 0 ? strollSpan.end : strollSpan.start
        var travel = walkSpeed * milliseconds / 1000
        if (travel < Math.abs(target - foxX)) {
            foxX += foxFacing * travel
            return
        }
        foxX = target
        if (foxFacing === (card === builderCard ? -1 : 1)) return chooseActivity()
        foxFacing = -foxFacing
    }
    function snapToEdge() {
        if (!canAnimate || activity === "rest") return
        if (activity === "stroll") return startStroll(card)
        if (activity === "perch" && card) startPerch(card)
    }
    function scheduleSnap() { if (activity !== "") Qt.callLater(snapToEdge) }
    function watch(card) {
        for (var name of ["x", "y", "width", "height"]) card[name + "Changed"].connect(scheduleSnap)
    }
    onNowChanged: {
        if (now > handledNow && canAnimate) advance(now - handledNow)
        handledNow = now
    }
    onCanAnimateChanged: if (activity !== "") canAnimate ? chooseActivity() : rest()
    Component.onCompleted: {
        [builderCard, reviewerCard].forEach(watch)
        canAnimate ? chooseActivity() : rest()
    }
    Timer {
        interval: 33
        repeat: true
        running: root.canAnimate && root.clockEnabled
        onTriggered: root.now += interval
    }
    Kitsune {
        objectName: "homeKitsune"
        x: root.foxX
        y: root.foxY
        width: 96
        height: 86
        scale: root.drawnScale
        transformOrigin: Item.TopLeft
        pose: root.foxPose
        facing: root.foxFacing
        moving: root.activity === "stroll"
        motionEnabled: root.motionEnabled
        active: root.canAnimate
    }
}
