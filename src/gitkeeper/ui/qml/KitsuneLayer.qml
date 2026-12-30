import QtQuick

Item {
    id: root
    property Item builderCard: null
    property Item reviewerCard: null
    property Item activityPanel: null
    property var obstacleRoot: null
    property var randomSource: Math.random
    property bool active: true
    property bool motionEnabled: true
    property bool clockEnabled: true
    property bool needsOwner: false
    property string urgentStage: ""
    property real urgentTargetX: 0
    property var urgentStart: null
    property var urgentEnd: null
    property var activityReturn: null
    property int urgentElapsed: 0
    property int urgentDuration: 0
    property real urgentArc: 0
    property int now: 0
    property int handledNow: 0
    property string activity: ""
    property var card: null
    property var strollSpan: null
    property var chaseSpan: null
    property int perchRemaining: 0
    property int activityRemaining: 0; property int pounceCount: 0
    property int activitySide: 1; property int puffCount: 0
    property string lastActivity: ""; property string butterflyStage: ""
    property real butterflyX: 0; property real butterflyY: 0; property real butterflyExitX: 0
    property real pounceStartX: 0; property real pounceStartY: 0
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
    readonly property real runSpeed: 31 / (0.40 * 0.40) * foxScale
    readonly property bool canAnimate: active && motionEnabled && visible
        && Window.visibility !== Window.Minimized && Window.visibility !== Window.Hidden
    readonly property string foxPose: activity === "guard" ? "perch"
        : activity === "gapJump" ? "jump"
        : activity === "urgentRun" ? "run"
        : activity === "butterfly"
        ? (butterflyStage === "chase" ? "run" : butterflyStage === "enter" ? "crouch" : "sit")
        : ({ "perch": "perch", "yawn": "yawn", "stroll": "walk", "crouch": "crouch",
        "pounce": "jump", "nap": "sleep", "stretch": "stretch" })[activity] || "sit"
    readonly property rect bodyBox: activity === "perch" || activity === "yawn" || activity === "guard"
        ? Qt.rect(foxX + (activity === "yawn" && foxFacing < 0 ? -36 : 0) * foxScale,
        foxY, (activity === "yawn" ? 132 : 96) * foxScale, footOffset)
        : activity === "nap" ? Qt.rect(foxX, foxY, 96 * foxScale, 91 * foxScale)
        : Qt.rect(foxX - 37 * drawnScale, foxY, 170 * drawnScale, 77 * drawnScale)
    readonly property rect tailBox: activity === "perch" || activity === "yawn" || activity === "guard" ? Qt.rect(
        foxX + (foxFacing > 0 ? 22 : 55) * foxScale, foxY + 70 * foxScale, 18 * foxScale, 57 * foxScale) : bodyBox
    readonly property bool puffing: activity === "yawn" && 1250 - activityRemaining >= 420 && 1250 - activityRemaining < 760
    readonly property real puffProgress: Math.max(0, Math.min(1, (830 - activityRemaining) / 340))
    readonly property real poseProgress: activity === "stretch" ? (1400 - activityRemaining) / 1400 : 0
    readonly property bool butterflyVisible: ["butterfly", "crouch", "pounce"].includes(activity)
    Accessible.ignored: true

    function cardLeft(card) { return card.mapToItem(root, 0, 0).x }
    function cardTop(card) { return card.mapToItem(root, 0, 0).y }
    function cardRight(card) { return cardLeft(card) + card.width }
    function panelLeft() { return activityPanel.mapToItem(root, 0, 0).x }
    function panelTop() { return activityPanel.mapToItem(root, 0, 0).y }
    function panelBottom() { return activityPanel.mapToItem(root, 0, activityPanel.height).y }
    function panelSpans(napping) {
        if (!activityPanel) return []; var offset = napping ? 0 : -bodyInset, width = napping ? 96 * foxScale : bodyWidth
        var height = napping ? 91 * foxScale : footOffset, y = panelBottom() - height; var spans = [{ start: panelLeft() - offset, end: panelLeft() + activityPanel.width - width - offset }]
        for (var block of obstacles()) if (verticalOverlap(y, height, block)) spans = cutSpans(
            spans, block.x - offset - width, block.x + block.width - offset)
        return spans.filter(span => span.end > span.start)
    }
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
        return spans.filter(span => span.end > span.start)
    }
    function randomPlace(card) {
        var spans = freeSpans(card, true)
        if (spans.length === 0) return null
        var pick = randomSource() * spans.length
        var span = spans[Math.floor(pick)]
        return span.start + (span.end - span.start) * (pick % 1)
    }
    function nearestPerch(card) {
        var spans = freeSpans(card, true), best = null
        for (var span of spans) {
            var x = Math.max(span.start, Math.min(span.end, foxX))
            if (best === null || Math.abs(x - foxX) < Math.abs(best - foxX)) best = x
        }
        return best
    }
    function nearestSpan(spans, fromX) {
        var nearest = null, distance = Infinity
        for (var span of spans) {
            var x = Math.max(span.start, Math.min(span.end, fromX))
            if (Math.abs(x - fromX) < distance) { nearest = span; distance = Math.abs(x - fromX) }
        }
        return nearest
    }
    function nearestRunX(card, fromX) {
        var span = nearestSpan(freeSpans(card, false), fromX)
        return span === null ? null : Math.max(span.start, Math.min(span.end, fromX))
    }
    function runEndpoint(card, fromX, toward) {
        var nearest = nearestSpan(freeSpans(card, false), fromX)
        return nearest === null ? null : toward > 0 ? nearest.end : nearest.start
    }
    function beginUrgentSegment(kind, stage, x, y) {
        activity = kind; urgentStage = stage
        urgentStart = { x: foxX, y: foxY }; urgentEnd = { x: x, y: y }
        urgentElapsed = 0
        urgentDuration = Math.max(1, Math.ceil(1000 * Math.max(Math.abs(x - foxX), Math.abs(y - foxY)) / runSpeed))
        urgentArc = kind === "gapJump" ? activityReturn.arc : 0
        foxFacing = x === foxX ? -1 : x > foxX ? 1 : -1
    }
    function startGuard() {
        activity = "guard"; urgentStage = "guard"; card = reviewerCard
        foxX = urgentTargetX; foxY = cardTop(reviewerCard) - footOffset; foxFacing = -1
        butterflyStage = ""
    }
    function startGapJump() {
        beginUrgentSegment("gapJump", "landing", activityReturn.x, activityReturn.y)
    }
    function startUrgent() {
        if (!needsOwner) return false
        var target = nearestPerch(reviewerCard); if (target === null) { rest(); return false }
        urgentTargetX = target
        if (activity === "guard") { startGuard(); return true }
        if (!canAnimate) { startGuard(); return true }
        if (card === null && ["butterfly", "crouch", "pounce", "nap", "stretch"].includes(activity)) {
            if (activityReturn !== null && activityReturn.card) {
                card = activityReturn.card; foxX = activityReturn.x; foxY = activityReturn.y
                activityReturn = null
                return startUrgent()
            }
            startGuard(); return true
        }
        if (card === reviewerCard) {
            var reviewerStart = nearestRunX(reviewerCard, foxX)
            if (reviewerStart === null) { startGuard(); return true }
            foxX = reviewerStart; foxY = cardTop(reviewerCard) - footOffset
            beginUrgentSegment("urgentRun", "perch", target, foxY)
            return true
        }
        if (card === builderCard) {
            var toward = cardLeft(reviewerCard) >= cardLeft(builderCard) ? 1 : -1
            var takeoff = runEndpoint(builderCard, foxX, toward)
            var arrival = runEndpoint(reviewerCard, takeoff, -toward)
            if (takeoff === null || arrival === null) { startGuard(); return true }
            var builderStart = nearestRunX(builderCard, foxX)
            if (builderStart === null) { startGuard(); return true }
            activityReturn = { x: arrival, y: cardTop(reviewerCard) - footOffset, arc: 28 }
            foxX = builderStart; foxY = cardTop(builderCard) - footOffset
            beginUrgentSegment("urgentRun", "gap", takeoff, foxY)
            return true
        }
        startGuard(); return true
    }
    function advanceUrgent(milliseconds) {
        var left = milliseconds
        while (left > 0 && needsOwner && activity !== "guard") {
            var step = Math.min(left, urgentDuration - urgentElapsed)
            urgentElapsed += step
            var progress = urgentElapsed / urgentDuration
            foxX = urgentStart.x + (urgentEnd.x - urgentStart.x) * progress
            foxY = urgentStart.y + (urgentEnd.y - urgentStart.y) * progress
                - (activity === "gapJump" ? urgentArc * Math.sin(progress * Math.PI) : 0)
            left -= step
            if (urgentElapsed < urgentDuration) return
            foxX = urgentEnd.x; foxY = urgentEnd.y
            if (urgentStage === "gap") startGapJump()
            else if (urgentStage === "landing") {
                card = reviewerCard
                beginUrgentSegment("urgentRun", "perch", urgentTargetX, foxY)
            } else if (urgentStage === "perch") startGuard()
            else return
        }
    }
    function startPerch(preferred, fallback) {
        var chosen = preferred || (activity === "stroll" && card ? card
            : randomSource() < 0.5 ? builderCard : reviewerCard)
        var x = randomPlace(chosen)
        if (x === null && !fallback)
            return startPerch(chosen === builderCard ? reviewerCard : builderCard, true)
        if (x === null) { activity = "rest"; card = null; foxX = 22.2; foxY = 0; foxFacing = 1; return false }
        activity = "perch"
        card = chosen
        foxX = x
        foxY = cardTop(chosen) - footOffset
        foxFacing = chosen === builderCard ? 1 : -1
        perchRemaining = 5000 + Math.floor(randomSource() * 15001)
        lastActivity = "perch"
        if (randomSource() < 1 / 3) startYawn()
        return true
    }
    function startYawn() {
        if (activity !== "perch" || !card) return false; var flame = Qt.rect(
            foxX + (foxFacing > 0 ? 80 : -55) * foxScale, foxY + 20 * foxScale, 55 * foxScale, 50 * foxScale)
        for (var block of obstacles()) if (flame.x < block.x + block.width && flame.x + flame.width > block.x
            && flame.y < block.y + block.height && flame.y + flame.height > block.y) return false
        activity = "yawn"; activityRemaining = 1250; puffCount++; return true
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
            return false
        }
        foxFacing = chosen === builderCard ? 1 : -1
        strollSpan = spans[foxFacing > 0 ? spans.length - 1 : 0]
        card = chosen
        foxX = foxFacing > 0 ? strollSpan.start : strollSpan.end
        foxY = cardTop(chosen) - footOffset
        activity = "stroll"
        lastActivity = "stroll"
        return true
    }
    function butterflyPlace(startX, span) {
        // The 211 px exit distance is firstX offset 90 + ≈ 121 px of butterfly travel.
        var exitX = Math.max(span.start - bodyInset,
            Math.min(span.end - bodyInset + bodyWidth - 22, startX + foxFacing * 211))
        var firstX = startX + foxFacing * 90
        var left = Math.min(firstX, exitX), width = Math.abs(exitX - firstX) + 22, blocks = obstacles()
        for (var y = panelBottom() - footOffset - 20; y >= panelTop() + 4; --y) {
            var clear = true
            for (var block of blocks) {
                var flight = verticalOverlap(y, 18, block) && left < block.x + block.width && left + width > block.x
                var exit = verticalOverlap(y - 80, 98, block) && exitX < block.x + block.width && exitX + 22 > block.x
                if (flight || exit) { clear = false; break }
            }
            if (clear) return { y: y, exitX: exitX }
        }
        return null
    }
    function startButterfly() {
        var spans = panelSpans(false), pounceY = panelBottom() - footOffset - 24
        for (var block of obstacles()) if (verticalOverlap(pounceY, footOffset + 24, block))
            spans = cutSpans(spans, block.x + bodyInset - bodyWidth, block.x + block.width + bodyInset)
        // The 170 px minimum covers ≈ 164 px: 99.8 run + 26 pounce + 12.4 run + 26 pounce.
        spans = spans.filter(span => span.end - span.start >= 170); if (!spans.length) return false
        activitySide = randomSource() < 0.5 ? 1 : -1; foxFacing = activitySide
        var ordered = activitySide > 0 ? spans : spans.slice().reverse()
        for (var span of ordered) {
            var startX = activitySide > 0 ? span.start : span.end, place = butterflyPlace(startX, span)
            if (place === null) continue
            if (card) activityReturn = { card: card, x: foxX, y: foxY }
            chaseSpan = span; foxX = startX; foxY = panelBottom() - footOffset; card = null
            butterflyX = foxX + foxFacing * 90; butterflyY = place.y; butterflyExitX = place.exitX
            butterflyStage = "enter"; activity = "butterfly"; activityRemaining = 900; pounceCount = 0
            lastActivity = "butterfly"; return true
        }
        return false
    }
    function startChase() {
        butterflyStage = "chase"; activity = "butterfly"; var distance = (butterflyX - foxX) * foxFacing
        activityRemaining = Math.max(80, Math.floor((distance - 55) / (runSpeed - 42) * 1000)) }
    function moveButterfly(milliseconds) {
        var left = chaseSpan.start - bodyInset, right = chaseSpan.end - bodyInset + bodyWidth - 22
        butterflyX = Math.max(left, Math.min(right, butterflyX + foxFacing * 42 * milliseconds / 1000))
    }
    function startNap() {
        var spans = panelSpans(true); if (!spans.length) return false
        activitySide = randomSource() < 0.5 ? -1 : 1; var span = activitySide < 0 ? spans[0] : spans[spans.length - 1]
        if (card) activityReturn = { card: card, x: foxX, y: foxY }
        foxX = activitySide < 0 ? span.start : span.end; foxFacing = -activitySide; foxY = panelBottom() - 91 * foxScale
        card = null; lastActivity = "nap"
        activity = "nap"; activityRemaining = 20000 + Math.floor(randomSource() * 40001); return true
    }
    function startStretch() {
        if (activity !== "nap") return false; var spans = panelSpans(false)
        if (!spans.length) { chooseActivity(); return false }
        var span = activitySide < 0 ? spans[0] : spans[spans.length - 1]
        foxX = activitySide < 0 ? span.start : span.end; foxY = panelBottom() - footOffset
        activity = "stretch"; activityRemaining = 1400; return true
    }
    function chooseActivity() {
        if (needsOwner) return startUrgent()
        if (!canAnimate) return rest()
        if (activity === "") return randomSource() < 0.5 ? startStroll() : startPerch()
        var choices = ["stroll", "perch", "butterfly", "nap"].filter(name => name !== lastActivity)
        var first = Math.floor(randomSource() * choices.length);
        for (var i = 0; i < choices.length; ++i) {
            var next = choices[(first + i) % choices.length]
            if ((next === "stroll" && startStroll()) || (next === "perch" && startPerch())
                || (next === "butterfly" && startButterfly()) || (next === "nap" && startNap())) return
        }
        rest()
    }
    function rest() {
        startStroll()
        activity = "rest"
    }
    function advance(milliseconds) {
        if (needsOwner) {
            if (!["urgentRun", "gapJump", "guard"].includes(activity)) startUrgent()
            advanceUrgent(milliseconds)
            return
        }
        if (activity === "perch") {
            perchRemaining -= milliseconds
            if (perchRemaining <= 0) chooseActivity()
            return
        }
        if (activity === "yawn" || activity === "nap" || activity === "stretch") {
            activityRemaining -= milliseconds
            if (activityRemaining > 0) return
            if (activity === "yawn") activity = "perch"
            else if (activity === "nap") startStretch()
            else chooseActivity()
            return
        }
        if (activity === "crouch") {
            moveButterfly(Math.min(milliseconds, activityRemaining)); activityRemaining -= milliseconds
            if (activityRemaining <= 0) { activity = "pounce"; activityRemaining = 460; pounceStartX = foxX; pounceStartY = foxY }
            return
        }
        if (activity === "pounce") {
            moveButterfly(Math.min(milliseconds, activityRemaining))
            var elapsed = 460 - activityRemaining, flight = Math.min(1, elapsed / 300)
            foxX = pounceStartX + foxFacing * 26 * flight; foxY = pounceStartY - 24 * Math.sin(flight * Math.PI)
            activityRemaining -= milliseconds
            if (activityRemaining <= 0) {
                foxY = pounceStartY; pounceCount++
                if (pounceCount < 2) startChase()
                else {
                    butterflyStage = "exit"; activity = "butterfly"; activityRemaining = 700; butterflyX = butterflyExitX
                }
            }
            return
        }
        if (activity === "butterfly") {
            var step = Math.min(milliseconds, activityRemaining)
            if (butterflyStage !== "exit") {
                moveButterfly(step)
                if (butterflyStage === "chase") foxX += foxFacing * runSpeed * step / 1000
            } else butterflyY -= 80 * step / 700
            activityRemaining -= milliseconds
            if (activityRemaining > 0) return
            if (butterflyStage === "exit") chooseActivity()
            else if (butterflyStage === "enter") startChase()
            else { butterflyStage = "crouch"; activity = "crouch"; activityRemaining = 160 }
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
        if (needsOwner) return startUrgent()
        if (!canAnimate || activity === "rest") return
        if (activity === "stroll") return startStroll(card)
        if (activity === "yawn") activity = "perch"
        if (activity === "perch" && card) { if (!startPerch(card)) startStroll() }
        if (["butterfly", "crouch", "pounce"].includes(activity) && !startButterfly()) chooseActivity()
        if (activity === "nap") startNap()
        if (activity === "stretch") {
            var remaining = activityRemaining; activity = "nap"
            if (startStretch()) activityRemaining = remaining
        }
    }
    function scheduleSnap() { if (activity !== "") Qt.callLater(snapToEdge) }
    function watch(card) {
        if (card) for (var name of ["x", "y", "width", "height"]) card[name + "Changed"].connect(scheduleSnap)
    }
    onNowChanged: {
        if (now > handledNow && canAnimate) advance(now - handledNow)
        handledNow = now
    }
    onNeedsOwnerChanged: {
        if (needsOwner) startUrgent()
        else if (["urgentRun", "gapJump", "guard"].includes(activity)) {
            activity = ""; urgentStage = ""; activityReturn = null; card = null
            canAnimate ? chooseActivity() : rest()
        }
    }
    onCanAnimateChanged: if (activity !== "") {
        if (needsOwner) startUrgent()
        else if (canAnimate) { if (activity === "rest") activity = ""; chooseActivity() }
        else rest()
    }
    Component.onCompleted: {
        [builderCard, reviewerCard, activityPanel].forEach(watch)
        needsOwner ? startUrgent() : canAnimate ? chooseActivity() : rest()
    }
    Timer {
        objectName: "kitsuneClock"
        interval: ["perch", "guard", "nap", "rest"].includes(root.activity) ? 100 : 40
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
        externalClock: true
        phase: root.canAnimate ? root.foxPose === "run" ? (root.now % 400) / 400
            : root.foxPose === "walk" ? (root.now % 840) / 840 : (root.now % 3600) / 3600 : 0
        facing: root.foxFacing
        moving: root.activity === "stroll" || root.foxPose === "run"
        puffing: root.puffing
        puffProgress: root.puffProgress
        poseProgress: root.poseProgress
        motionEnabled: root.motionEnabled
        active: root.canAnimate
    }
    KitsuneButterfly {
        objectName: "kitsuneButterfly"
        x: root.butterflyX; y: root.butterflyY
        visible: root.butterflyVisible
        phase: root.now / 900
    }
}
