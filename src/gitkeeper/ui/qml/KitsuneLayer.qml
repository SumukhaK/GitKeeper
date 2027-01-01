import QtQuick
import "KitsuneRoute.js" as Route

Item {
    id: root
    property Item builderCard: null
    property Item reviewerCard: null
    property Item activityPanel: null
    property Item headlineText: null; property Item usageCard: null
    property Item footerItem: null // the line at the bottom that she peeks over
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
    property var routeLines: []; property var climbSteps: []; property int routeIndex: 0; property var routeStep: null
    property int routeElapsed: 0; property int lastClimbAt: -60000; property int climbDirection: 1
    property var escapeTarget: null; property var climbStart: null; property var activeDips: []; property real travelTilt: 0
    property real headTilt: 0; property real tailRootAngle: 0; property real climbEarAngle: 0
    property int tails: 1
    property int merges: 0; property int celebrated: 0; property int celebration: 0
    property bool growing: false; readonly property int showLength: !growing ? 8000 : tails > 8 ? 6000 : 3200
    // Each repository has its own Kitsune. `known` has the tails she showed there, `earned` those she has.
    property string repository: ""; property var repositoryTails: ({})
    property string shownRepository: ""; property var known: ({}); property var earned: ({})
    property var kitsunes: []; property var colours: ({}); property int colour: 0
    property int change: -1 // milliseconds into the 1.8 seconds in which another Kitsune takes over
    property bool leaving: false; property bool arriving: false // in smoke: she was not here before, or won't be after
    property string previous: "" // whose Kitsune was up before this one
    property var others: []; property int sinceCheck: 0; property var around: [] // places of the sleeping ones; since she looked at hers
    readonly property real presence: change < 0 ? 1
        : change < 750 ? Math.max(0, Math.min(1, leaving ? (450 - change) / 350 : (750 - change) / 400))
        : Math.max(0, Math.min(1, arriving ? (change - 870) / 400 : (change - 750) / 500))
    property var wallClock: Date.now; property real lastFireAt: 0
    property bool foxFire: false; property real fireLevel: 0
    property int surprise: 0 // milliseconds into her peek or her time as a teapot
    property real footerTop: 0; property var peekPlaces: []; property int lastTeapotAt: -3600000
    readonly property bool teapot: activity === "teapot" && surprise >= 850 && surprise < 3850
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
        : activity === "gapJump" || activity === "climbEscape" ? "jump"
        : activity === "climb" ? (routeStep && routeStep.kind === "jump" ? "jump" : "trot")
        : activity === "urgentRun" ? "run"
        : teapot ? "teapot"
        : activity === "butterfly"
        ? (butterflyStage === "chase" ? "run" : butterflyStage === "enter" ? "crouch" : "sit")
        : ({ "perch": "perch", "yawn": "yawn", "stroll": "walk", "crouch": "crouch",
        "pounce": "jump", "celebrate": "celebrate", "nap": "sleep", "stretch": "stretch" })[activity] || "sit"
    readonly property rect bodyBox: activity === "perch" || activity === "yawn" || activity === "guard"
        ? Qt.rect(foxX + (activity === "yawn" && foxFacing < 0 ? -36 : 0) * foxScale,
        foxY, (activity === "yawn" ? 132 : 96) * foxScale, footOffset)
        : activity === "nap" ? Qt.rect(foxX, foxY, 96 * foxScale, 91 * foxScale)
        : activity === "peek" ? Qt.rect(foxX - 14, foxY, 96 * foxScale + 28, footerTop - foxY)
        : Qt.rect(foxX - 37 * drawnScale, foxY, 170 * drawnScale, 77 * drawnScale)
    // Where her hanging tail can swing, in her own 96 px space and as she faces right. It ends above the card's first line.
    readonly property rect hangingRoom: Qt.rect(14.2, 70, 28.5, 42.5)
    readonly property rect tailBox: activity === "perch" || activity === "yawn" || activity === "guard" ? Qt.rect(
        foxX + (foxFacing > 0 ? hangingRoom.x : 96 - hangingRoom.right) * foxScale, foxY + hangingRoom.y * foxScale,
        hangingRoom.width * foxScale, hangingRoom.height * foxScale) : bodyBox
    readonly property bool puffing: activity === "yawn" && 1250 - activityRemaining >= 420 && 1250 - activityRemaining < 760
    readonly property real puffProgress: Math.max(0, Math.min(1, (830 - activityRemaining) / 340))
    readonly property real poseProgress: activity === "stretch" ? (1400 - activityRemaining) / 1400 : 0
    readonly property bool butterflyVisible: ["butterfly", "crouch", "pounce"].includes(activity)
    Accessible.ignored: true
    clip: activity === "peek" // the layer ends at the footer then, which hides the rest of her
    opacity: presence; layer.enabled: presence < 1 // she fades as one, not part by part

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
    function obstacles(controlsOnly, withoutOthers) {
        var found = []
        function visit(item) {
            if (item !== obstacleRoot && (!item.visible || item.opacity === 0)) return
            var mark = item.objectName.endsWith("Dot") || item.objectName.endsWith("Ring")
            var words = item.text !== undefined && (item.text !== "" || item.pressed !== undefined)
            if (item !== root && (controlsOnly ? item.pressed !== undefined : mark || words)) {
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
        return withoutOthers ? found : found.concat(others)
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
        var tailOffset = (card === builderCard ? hangingRoom.x : 96 - hangingRoom.right) * foxScale
        for (var block of obstacles()) {
            if (verticalOverlap(y, footOffset, block))
                spans = cutSpans(spans, block.x - offset - width, block.x + block.width - offset)
            if (perched && verticalOverlap(y + hangingRoom.y * foxScale, hangingRoom.height * foxScale, block)) {
                var tailX = block.x - tailOffset
                spans = cutSpans(spans, tailX - hangingRoom.width * foxScale, tailX + block.width)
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
    function visibleLine(item) {
        if (!item || item.text === undefined || item.text === "" || item.width <= 0 || item.height <= 0) return false
        for (var current = item; current; current = current.parent) {
            if (!current.visible || current.opacity === 0 || current.pressed !== undefined) return false
            var top = item.mapToItem(current, 0, 0).y
            if (current.clip && (top < 0 || top + item.height > current.height)) return false
        }
        var scene = item.mapToItem(null, 0, 0)
        return scene.x + item.width > 0 && scene.x < root.Window.width && scene.y + item.height > 0 && scene.y < root.Window.height
    }
    function snapshotLines() {
        var found = [], serial = 0
        function visit(item) {
            if (visibleLine(item)) {
                var point = item.mapToItem(root, 0, 0), width = item.width
                if (item.contentWidth !== undefined && item.horizontalAlignment === Text.AlignLeft) width = Math.min(width, item.contentWidth)
                var id = item.objectName || "kitsuneLine" + serial++
                if (found.some(line => line.id === id)) id += "#" + serial++
                found.push({ id: id, item: item, x: point.x, y: point.y, width: width, itemWidth: item.width, height: item.height, visible: true })
            }
            for (var i = 0; i < item.children.length; ++i) visit(item.children[i])
        }
        for (var routeRoot of [headlineText, builderCard, reviewerCard, activityPanel, usageCard]) if (routeRoot) visit(routeRoot)
        return found
    }
    function lineById(lineId) { return routeLines.find(line => line.id === lineId) }
    function lineChanged(line) {
        if (!line || !line.item || !visibleLine(line.item)) return true
        var point = line.item.mapToItem(root, 0, 0)
        return Math.abs(point.x - line.x) > 0.01 || Math.abs(point.y - (line.item.kitsuneDip || 0) - line.y) > 0.01 || Math.abs(line.item.width - line.itemWidth) > 0.01 || Math.abs(line.item.height - line.height) > 0.01
    }
    function resetClimb() {
        routeLines = []; climbSteps = []; routeStep = null; routeIndex = 0; routeElapsed = 0; escapeTarget = null; travelTilt = 0; headTilt = 0; tailRootAngle = 0; climbEarAngle = 0
    }
    function clearDips() { for (var dip of activeDips) if (dip.line.item) dip.line.item.kitsuneDip = 0; activeDips = [] }
    function dipLine(lineId) {
        var line = lineById(lineId)
        if (!line || !line.item || line.item.kitsuneDip === undefined) return
        line.item.kitsuneDip = 0; activeDips.push({ line: line, elapsed: 0 })
    }
    function advanceDips(milliseconds) {
        activeDips = activeDips.filter(dip => dip.line.item && dip.elapsed < 700)
        for (var dip of activeDips) {
            dip.elapsed = Math.min(700, dip.elapsed + milliseconds)
            var down = Math.min(1, dip.elapsed / 80), back = Math.max(0, dip.elapsed - 80) / 620
            dip.line.item.kitsuneDip = dip.elapsed === 700 ? 0 : back === 0 ? 3 * (1 - (1 - down) * (1 - down))
                : -3 * Math.pow(2, -10 * back) * Math.sin((back * 10 - 0.75) * Math.PI * 2 / 3)
        }
    }
    function nearestSafeEdge() {
        var best = null
        function consider(x, y, targetCard) {
            var distance = Math.hypot(x - foxX, y - foxY); if (x !== null && (!best || distance < best.distance)) best = { x: x, y: y, card: targetCard, distance: distance }
        }
        for (var targetCard of [builderCard, reviewerCard]) {
            var x = nearestPerch(targetCard); consider(x === null ? nearestRunX(targetCard, foxX) : x, cardTop(targetCard) - footOffset, targetCard)
        }
        var span = nearestSpan(panelSpans(false), foxX); if (span) consider(Math.max(span.start, Math.min(span.end, foxX)), panelBottom() - footOffset, null)
        return best
    }
    function startClimbEscape() {
        var target = nearestSafeEdge(); resetClimb(); clearDips()
        if (!target) { rest(); return }
        escapeTarget = target; card = null; beginUrgentSegment("climbEscape", "escape", target.x, target.y)
    }
    function climbPosition(step, progress) {
        var hop = step.kind === "step", t = hop ? Math.min(1, progress / 0.75) : progress // she lands early and stands
        return { x: climbStart.x + (step.x - climbStart.x) * (hop ? (1 - Math.cos(Math.PI * t)) / 2 : t),
            y: climbStart.y + (step.y - footOffset - climbStart.y) * t
                - (climbDirection > 0 ? 9 : hop ? 15 : 28) * Math.sin(Math.PI * t) }
    }
    function stepIsSafe(step) {
        for (var progress of [0, 0.33, 0.66, 1]) {
            var position = climbPosition(step, progress)
            for (var block of obstacles(true))
                if (verticalOverlap(position.y, footOffset, block) && position.x - bodyInset < block.x + block.width
                        && position.x - bodyInset + bodyWidth > block.x) return false
        }
        return true
    }
    function updateClimbPose() {
        var t = Math.max(0, Math.min(1, (routeElapsed - 330) / 60)), remaining = routeStep && routeStep.kind !== "jump" ? (1 - t) * (1 - t) : 0
        travelTilt = (climbDirection < 0 ? -19 : 15) * remaining; headTilt = (climbDirection < 0 ? 10 : -8) * remaining
        tailRootAngle = (climbDirection < 0 ? 12 : -10) * remaining; climbEarAngle = (climbDirection < 0 ? 8 : 12) * remaining
    }
    function beginClimbStep() {
        if (routeIndex >= climbSteps.length) { resetClimb(); activity = ""; card = null; chooseActivity(); return }
        routeStep = climbSteps[routeIndex]; routeStep.contacted = false
        foxFacing = routeStep.x === foxX ? foxFacing : routeStep.x > foxX ? 1 : -1
        routeStep.duration = routeStep.kind === "step" ? 440 : 360
        routeElapsed = 0; climbStart = { x: foxX, y: foxY }
        if (routeStep.lineId && !stepIsSafe(routeStep)) startClimbEscape()
        else updateClimbPose()
    }
    function startClimb() {
        if (!canAnimate || needsOwner || activity === "climb" || activity === "climbEscape" || now - lastClimbAt < 60000) return false
        var from, goal, chosen = card
        if (chosen === builderCard || chosen === reviewerCard) {
            from = { x: foxX, y: cardTop(chosen) }; var span = nearestSpan(panelSpans(false), foxX); if (!span) return false
            goal = { x: Math.max(span.start, Math.min(span.end, foxX)), y: panelBottom() }
        } else {
            if (activity === "rest" || !activityPanel) return false
            from = { x: foxX, y: panelBottom() }; chosen = randomSource() < 0.5 ? builderCard : reviewerCard; var x = nearestPerch(chosen)
            if (x === null) { chosen = chosen === builderCard ? reviewerCard : builderCard; x = nearestPerch(chosen); if (x === null) return false }
            goal = { x: x, y: cardTop(chosen) }
        }
        var lines = snapshotLines(), steps = Route.route(from, goal, lines, randomSource, { body: footOffset,
            left: 17 * foxScale, right: 79 * foxScale, least: bodyInset, most: width - bodyWidth + bodyInset, leap: 400 })
        if (!steps.some(step => step.kind === "step")) return false
        resetClimb(); lastClimbAt = now; lastActivity = "climb"; routeLines = lines; climbSteps = steps
        climbDirection = goal.y < from.y ? -1 : 1; foxX = from.x; foxY = from.y - footOffset
        card = null; activity = "climb"; beginClimbStep(); return true
    }
    function advanceClimb(milliseconds) {
        var left = milliseconds
        while (left > 0 && activity === "climb") {
            if (routeStep.lineId && lineChanged(lineById(routeStep.lineId))) { startClimbEscape(); return }
            var step = Math.min(left, routeStep.duration - routeElapsed); routeElapsed += step
            var position = climbPosition(routeStep, routeElapsed / routeStep.duration); foxX = position.x; foxY = position.y
            if (routeStep.lineId && routeElapsed >= (routeStep.kind === "step" ? 330 : 360) && !routeStep.contacted) { routeStep.contacted = true; dipLine(routeStep.lineId) }
            updateClimbPose(); left -= step; if (routeElapsed < routeStep.duration) break
            foxX = routeStep.x; foxY = routeStep.y - footOffset; ++routeIndex; beginClimbStep()
        }
    }
    function runEndpoint(card, fromX, toward) {
        var nearest = nearestSpan(freeSpans(card, false), fromX)
        return nearest === null ? null : toward > 0 ? nearest.end : nearest.start
    }
    function beginUrgentSegment(kind, stage, x, y) {
        activity = kind; urgentStage = stage
        urgentStart = { x: foxX, y: foxY }; urgentEnd = { x: x, y: y }
        urgentElapsed = 0
        urgentDuration = kind === "climbEscape" ? 360 : Math.max(1, Math.ceil(1000 * Math.max(Math.abs(x - foxX), Math.abs(y - foxY)) / runSpeed))
        urgentArc = kind === "gapJump" || kind === "climbEscape" ? 28 : 0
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
        stopFoxFire()
        if (activity === "climb" || activity === "climbEscape") { resetClimb(); clearDips() }
        var target = nearestPerch(reviewerCard); if (target === null) { rest(); return false }
        urgentTargetX = target
        if (activity === "guard") { startGuard(); return true }
        if (!canAnimate) { startGuard(); return true }
        if (card === null && ["butterfly", "crouch", "pounce", "nap", "stretch", "teapot"].includes(activity)) {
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
        while (left > 0 && (needsOwner || activity === "climbEscape") && activity !== "guard") {
            var step = Math.min(left, urgentDuration - urgentElapsed)
            urgentElapsed += step
            var progress = urgentElapsed / urgentDuration
            foxX = urgentStart.x + (urgentEnd.x - urgentStart.x) * progress
            foxY = urgentStart.y + (urgentEnd.y - urgentStart.y) * progress
                - urgentArc * Math.sin(progress * Math.PI)
            left -= step
            if (urgentElapsed < urgentDuration) return
            foxX = urgentEnd.x; foxY = urgentEnd.y
            if (urgentStage === "gap") startGapJump()
            else if (urgentStage === "landing") {
                card = reviewerCard
                beginUrgentSegment("urgentRun", "perch", urgentTargetX, foxY)
            } else if (urgentStage === "perch") startGuard()
            else if (urgentStage === "escape") {
                var target = escapeTarget
                resetClimb(); foxX = target.x; foxY = target.y; card = target.card; activity = ""
                if (!target.perch || hasShow()) chooseActivity()
                else { activity = "perch"; foxY = cardTop(card) - footOffset; foxFacing = card === builderCard ? 1 : -1 }
            } else return
        }
    }
    function isNight() { var hour = new Date(wallClock()).getHours(); return hour >= 20 || hour < 6 }
    function maybeFoxFire() {
        foxFire = canAnimate && isNight() && wallClock() - lastFireAt >= 3600000 && randomSource() < 0.25
        if (foxFire) lastFireAt = wallClock()
    }
    function advanceFoxFire(milliseconds) {
        if (foxFire && (activity !== "stroll" || !isNight())) foxFire = false
        fireLevel = Math.max(0, Math.min(1, fireLevel + (foxFire ? milliseconds : -milliseconds) / 200))
    }
    function stopFoxFire() { foxFire = false; fireLevel = 0 }
    function celebrationPlace() {
        // Her open tails need the room of a walk, not of a perch: nothing hangs over the card.
        var best = null
        for (var edge of [builderCard, reviewerCard]) {
            var x = nearestRunX(edge, foxX); if (x === null) continue
            var y = cardTop(edge) - footOffset, distance = Math.hypot(x - foxX, y - foxY)
            if (!best || distance < best.distance) best = { x: x, y: y, card: edge, distance: distance }
        }
        return best
    }
    function startCelebration() {
        var place = celebrationPlace(); if (!place) return false
        if (place.distance > 1) {
            resetClimb(); escapeTarget = place; card = null; beginUrgentSegment("climbEscape", "escape", place.x, place.y)
            return true
        }
        foxX = place.x; foxY = place.y; card = place.card; butterflyStage = ""; activityReturn = null
        growing = celebrated >= merges
        if (growing) tails = ++known[shownRepository]
        else ++celebrated
        celebration = 0; activity = "celebrate"; lastActivity = "celebrate"; return true
    }
    function hasShow() { return change < 0 && (celebrated < merges || earned[shownRepository] > known[shownRepository]) }
    function noticeSteps() {
        // What she earns while nobody can see it is simply hers; the rest waits for its moment.
        for (var name in repositoryTails) {
            var count = repositoryTails[name]
            if (known[name] === undefined || !motionEnabled || !canAnimate && count > earned[name]) known[name] = count
            earned[name] = count
        }
        if (activity !== "celebrate") tails = known[shownRepository] || tails
        noticeShow()
    }
    function showRepository() {
        previous = shownRepository; shownRepository = repository; tails = known[repository] || 1; colour = colours[repository] || 0
    }
    function noticeKitsunes() {
        for (var kitsune of kitsunes) colours[kitsune.repository] = kitsune.colour
        colour = colours[shownRepository] || 0
    }
    function noticeRepository() {
        if (repository === shownRepository) return
        if (shownRepository === "" || !canAnimate) { change = -1; showRepository() }
        else if (change < 0 && activity !== "celebrate") change = 0
        else if (change >= 750) change = 750 - 400 * presence // she leaves again from where she is
    }
    function advanceChange(milliseconds) {
        var before = change; change += milliseconds
        if (before < 750 && change >= 750) {
            if (!needsOwner) { resetClimb(); clearDips(); stopFoxFire(); butterflyStage = ""; activityReturn = null; activity = "" }
            showRepository(); if (!needsOwner) chooseActivity()
        }
        if (change >= 1800) { change = -1; noticeShow() }
    }
    function noticeShow() {
        if (!motionEnabled) { celebrated = merges; return }
        if (!hasShow() || !canAnimate || needsOwner || ["", "climb", "climbEscape", "celebrate", "peek", "teapot"].includes(activity)) return
        if (card || !startClimb()) startCelebration()
    }
    function advanceCelebration(milliseconds) {
        var second = Math.floor(celebration / 1000); celebration = Math.min(showLength, celebration + milliseconds)
        if (celebration === showLength) chooseActivity()
        else if (Math.floor(celebration / 1000) > second) keepClear() // a text may have grown under her
    }
    function keepClear() {
        var place = celebrationPlace(); if (!place) { chooseActivity(); return }
        foxX = place.x; foxY = place.y; card = place.card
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
            foxX + (foxFacing > 0 ? 80 : -55) * foxScale, foxY, 55 * foxScale, footOffset)
        for (var block of obstacles()) if (flame.x < block.x + block.width && flame.x + flame.width > block.x
            && flame.y < block.y + block.height && flame.y + flame.height > block.y) return false
        activity = "yawn"; activityRemaining = 1250; puffCount++; return true
    }
    function startStroll(preferred) {
        if (!placeStroll(preferred)) return false
        if (!foxFire) maybeFoxFire()
        return true
    }
    function placeStroll(preferred) {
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
        if (hasShow() && startCelebration()) return
        if (activity === "") return randomSource() >= 0.5 ? startPerch() : startPeek() || startStroll()
        var choices = ["stroll", "perch", "butterfly", "nap"]
        if (now - lastClimbAt >= 60000) choices.push("climb")
        choices = choices.filter(name => name !== lastActivity)
        var first = Math.floor(randomSource() * choices.length);
        for (var i = 0; i < choices.length; ++i) {
            var next = choices[(first + i) % choices.length]
            if ((next === "stroll" && (startPeek() || startStroll())) || (next === "perch" && startPerch())
                || (next === "butterfly" && startButterfly()) || (next === "nap" && startNap())
                || (next === "climb" && startClimb())) return
        }
        rest()
    }
    function peekSpans() {
        if (!footerItem) return []
        footerTop = footerItem.mapToItem(root, 0, 0).y
        // One of several tails may slip out, up to 14 px beside her.
        var size = 96 * foxScale + 14, height = 36 * foxScale, spans = [{ start: 14, end: width - size }]
        for (var block of obstacles()) if (verticalOverlap(footerTop - height, height, block))
            spans = cutSpans(spans, block.x - size, block.x + block.width + 14)
        return spans.filter(span => span.end > span.start)
    }
    function anywhere(spans) {
        var left = randomSource() * spans.reduce((sum, span) => sum + span.end - span.start, 0)
        for (var span of spans) {
            if (left <= span.end - span.start) return span.start + left
            left -= span.end - span.start
        }
        return null
    }
    function startPeek() { // one time in five she looks over the footer, twice, before she walks in
        if (change >= 0 || randomSource() >= 0.2) return false
        var spans = peekSpans(), first = anywhere(spans); if (first === null) return false
        var second = anywhere(cutSpans(spans, first - 80, first + 80)); if (second === null) return false
        peekPlaces = [first, second]; card = null; activityReturn = null
        activity = "peek"; surprise = 0; advancePeek(0); return true
    }
    function advancePeek(milliseconds) {
        surprise += milliseconds
        if (surprise >= 2850) { startStroll(); return }
        var second = surprise >= 1500, time = surprise % 1500
        var up = time < 450 ? 1 - Math.pow(1 - time / 450, 3) : time < 1050 ? 1 : Math.max(0, 1 - Math.pow((time - 1050) / 300, 2))
        foxX = peekPlaces[second ? 1 : 0]; foxFacing = second ? 1 : -1; foxY = footerTop - 36 * foxScale * up
    }
    function startTeapot() {
        if (now - lastTeapotAt < 3600000) return false
        // The leaf falls from above her.
        for (var block of obstacles()) if (verticalOverlap(foxY - 36 * foxScale, 60 * foxScale, block)
            && foxX < block.x + block.width && foxX + 96 * foxScale > block.x) return false
        activity = "teapot"; surprise = 0; return true
    }
    function advanceTeapot(milliseconds) {
        surprise += milliseconds
        if (surprise >= 700) lastTeapotAt = Math.max(lastTeapotAt, now - surprise + 700)
        if (surprise >= 4400) chooseActivity()
    }
    function keepSurprise() { // the window has a new size
        var spans = activity === "peek" ? peekSpans() : panelSpans(false)
        var places = activity === "peek" ? peekPlaces : [foxX]
        if (!places.every(x => spans.some(span => x >= span.start && x <= span.end))) startStroll()
        else if (activity === "peek") advancePeek(0)
        else foxY = panelBottom() - footOffset
    }
    function rest() {
        placeStroll()
        activity = "rest"
    }
    function checkPlace(milliseconds) { // something may appear under her without any card moving
        if ((sinceCheck += milliseconds) < 1000) return
        sinceCheck = 0; around = obstacles(false, true) // the sleeping ones look at it too
        if (change >= 0 || !["perch", "yawn", "guard", "nap"].includes(activity)) return
        var body = Qt.rect(foxX, foxY, 96 * foxScale, (activity === "nap" ? 91 : 77) * foxScale)
        if (!around.concat(others).some(block => [body, tailBox].some(box => verticalOverlap(box.y + 0.5, box.height - 1, block)
            && box.x + 0.5 < block.x + block.width && box.x + box.width - 0.5 > block.x))) return
        if (activity === "guard") { activity = "perch"; startUrgent(); return }
        var x = card ? nearestPerch(card) : null; if (x === null) { startClimbEscape(); return }
        escapeTarget = { x: x, y: foxY, card: card, perch: true }; beginUrgentSegment("climbEscape", "escape", x, foxY)
    }
    function advance(milliseconds) {
        if (change < 0) noticeRepository()
        checkPlace(milliseconds)
        if (change >= 0) advanceChange(milliseconds)
        if (needsOwner) {
            clearDips()
            if (!["urgentRun", "gapJump", "guard"].includes(activity)) startUrgent()
            advanceUrgent(milliseconds)
            return
        }
        advanceDips(milliseconds); advanceFoxFire(milliseconds)
        if (activity === "celebrate") { advanceCelebration(milliseconds); return }
        if (activity === "peek") { advancePeek(milliseconds); return }
        if (activity === "teapot") { advanceTeapot(milliseconds); return }
        if (activity === "climb") { advanceClimb(milliseconds); return }
        if (activity === "climbEscape") { advanceUrgent(milliseconds); return }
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
            else if (!startTeapot()) chooseActivity()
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
        if (activity === "climb") return startClimbEscape()
        if (activity === "celebrate") return keepClear()
        if (activity === "climbEscape" || !canAnimate || activity === "rest") return
        if (activity === "peek" || activity === "teapot") return keepSurprise()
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
        if (!card) return
        for (var name of ["x", "y", "width", "height"]) card[name + "Changed"].connect(scheduleSnap)
        // Longer words can reach under her tail. With motion she looks every second, without it only now.
        card.summaryChanged?.connect(() => { if (!canAnimate) scheduleSnap() })
    }
    onNowChanged: {
        if (now > handledNow && canAnimate) advance(now - handledNow)
        handledNow = now
    }
    onMergesChanged: noticeShow()
    onKitsunesChanged: noticeKitsunes()
    onRepositoryTailsChanged: noticeSteps()
    onRepositoryChanged: noticeRepository()
    onNeedsOwnerChanged: {
        if (needsOwner) startUrgent()
        else if (["urgentRun", "gapJump", "guard"].includes(activity)) {
            activity = ""; urgentStage = ""; activityReturn = null; card = null
            canAnimate ? chooseActivity() : rest()
        }
    }
    onCanAnimateChanged: if (activity !== "") {
        if (!canAnimate) { change = -1; noticeRepository(); noticeSteps() }
        if (needsOwner) startUrgent()
        else if (canAnimate) { if (activity === "rest") activity = ""; chooseActivity() }
        else { resetClimb(); clearDips(); stopFoxFire(); rest() }
    }
    Component.onCompleted: {
        [builderCard, reviewerCard, activityPanel].forEach(watch)
        for (var p = parent; p; p = p.parent) if (p.contentYChanged) { p.contentYChanged.connect(scheduleSnap); break }
        noticeKitsunes(); noticeRepository(); noticeSteps()
        needsOwner ? startUrgent() : canAnimate ? chooseActivity() : rest()
    }
    Timer {
        objectName: "kitsuneClock"
        interval: ["perch", "guard", "nap", "rest"].includes(root.activity) ? 100 : 40
        repeat: true
        running: root.canAnimate && root.clockEnabled
        onTriggered: root.now += interval
    }
    KitsuneMagic {
        objectName: "kitsuneMagic"
        x: root.foxX; y: root.foxY; scale: root.drawnScale; transformOrigin: Item.TopLeft
        facing: root.foxFacing; tails: root.tails
        flamePhase: root.fireLevel > 0 ? root.now % 2400 / 2400 : 0; fireLevel: root.fireLevel
        celebrating: root.activity === "celebrate"; celebration: root.celebration
        growing: root.growing; showLength: root.showLength
    }
    readonly property int twitch: canAnimate ? Math.max(0, now % 6000 - 5600) : 0 // the last 400 ms of six seconds: she blinks and flicks an ear
    readonly property bool calm: canAnimate && change < 0 && travelTilt === 0 && headTilt === 0 && tailRootAngle === 0
        && twitch === 0
    component Book: KitsuneFrames {
        x: usable ? root.foxX : 0; y: usable ? root.foxY : 0; scale: root.drawnScale; transformOrigin: Item.TopLeft
        fox: homeKitsune; look: [root.tails, root.colour, root.canAnimate, Screen.devicePixelRatio].join()
    }
    Book { id: walkBook; objectName: "kitsuneWalkBook"; count: 21; frame: usable ? root.now % 840 / 40 : 0; usable: root.calm && root.foxPose === "walk" }
    Book { id: runBook; count: 10; frame: usable ? root.now % 400 / 40 : 0; usable: root.calm && root.foxPose === "run" }
    Book { id: perchBook; count: 36; frame: usable ? root.now % 3600 / 100 : 0; usable: root.calm && root.foxPose === "perch" }
    readonly property bool showingBook: walkBook.showing || runBook.showing || perchBook.showing
    Kitsune {
        id: homeKitsune
        opacity: root.showingBook ? 0 : 1
        eyelid: root.twitch < 90 ? 1 - 0.92 * root.twitch / 90 : Math.min(1, 0.08 + 0.92 * (root.twitch - 90) / 130)
        objectName: "homeKitsune"
        x: root.showingBook ? 0 : root.foxX
        y: root.showingBook ? 0 : root.foxY
        width: 96
        height: 86
        scale: root.drawnScale
        transformOrigin: Item.TopLeft
        pose: root.foxPose; colour: root.colour
        tails: root.tails; celebration: root.celebration; growing: root.growing
        bow: root.change < 0 || root.change >= 750 || root.leaving ? 0 : Math.min(1, root.change / 350)
        externalClock: true
        phase: root.canAnimate && !root.showingBook && root.foxPose !== "sleep" ? root.foxPose === "run" ? (root.now % 400) / 400
            : root.foxPose === "trot" ? (root.now % 440) / 440
            : root.foxPose === "walk" ? (root.now % 840) / 840 : (root.now % 3600) / 3600 : 0
        facing: root.foxFacing
        moving: root.activity === "stroll" || root.activity === "climb" || root.foxPose === "run"
        travelTilt: root.travelTilt
        headTilt: root.headTilt
        tailRootAngle: root.tailRootAngle
        earAngle: root.activity === "climb" ? root.climbEarAngle : ["crouch", "stretch", "yawn"].includes(root.foxPose) ? 0
            : root.activity === "peek" ? root.foxFacing * (2 + 10 * Math.cos(Math.PI * Math.max(0, Math.min(1, (root.surprise % 1500 - 450) / 600))))
            : -16 * Math.min(1, root.twitch / 120, (400 - root.twitch) / 200)
        puffing: root.puffing
        puffProgress: root.puffProgress
        poseProgress: root.poseProgress
        motionEnabled: root.motionEnabled
        active: root.canAnimate
    }
    KitsuneSurprises {
        x: root.foxX; y: root.foxY; scale: root.foxScale; transformOrigin: Item.TopLeft
        elapsed: root.surprise; visible: root.activity === "teapot"
    }
    KitsuneButterfly {
        objectName: "kitsuneButterfly"
        x: root.butterflyX; y: root.butterflyY
        visible: root.butterflyVisible
        phase: visible ? root.now / 900 : 0
    }
}
