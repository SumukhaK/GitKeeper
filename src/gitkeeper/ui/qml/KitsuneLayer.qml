import QtQuick
Item {
    id: root
    property Item builderCard: null; property Item reviewerCard: null; property Item homeAnchor: null; property var obstacleRoot: null
    property var randomSource: Math.random; property bool active: true; property bool motionEnabled: true; property bool clockEnabled: true
    property int now: 0; property int handledNow: 0; property bool ready: false; property bool snapPending: false
    property string activity: ""; property string lastActivity: ""; property string perchCardName: ""; property var perchCard: null; property var strollCard: null
    property int strollDirection: 1; property int perchRemaining: 0; property real foxX: 0; property real foxY: 0; property int foxFacing: 1
    property string foxPose: "sit"; property bool foxMoving: false; property real jumpStartX: 0; property real jumpEndX: 0
    property real jumpBaseY: 0; property real jumpElapsed: 0; property int jumpDuration: 0
    readonly property real foxScale: 0.8; readonly property real bodyWidth: 96 * foxScale; readonly property real footOffset: 77 * foxScale
    readonly property real walkSpeed: 19 / (0.84 * 0.62) * foxScale; readonly property real runSpeed: 31 / (0.40 * 0.40) * foxScale
    readonly property bool canAnimate: active && motionEnabled && visible && (Window.visibility === undefined || (Window.visibility !== Window.Minimized && Window.visibility !== Window.Hidden))
    readonly property bool clockRunning: canAnimate && clockEnabled; readonly property rect bodyBox: Qt.rect(foxX, foxY, bodyWidth, footOffset)
    readonly property rect tailBox: activity === "perch" ? Qt.rect(foxX + (foxFacing > 0 ? 22 : 55) * foxScale, foxY + 70 * foxScale, 18 * foxScale, 57 * foxScale) : Qt.rect(0, 0, 0, 0)
    Accessible.ignored: true
    function cardLeft(card) { return card.mapToItem(root, 0, 0).x } function cardTop(card) { return card.mapToItem(root, 0, 0).y } function cardRight(card) { return cardLeft(card) + card.width } function overlaps(a, b) { return a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y }
    function obstacles() { var found = []; function visit(item) { if (item !== obstacleRoot && (!item.visible || item.opacity === 0)) return
            if (item !== root && item.text !== undefined && item.text !== "") { var p = item.mapToItem(root, 0, 0); found.push(Qt.rect(p.x, p.y, item.width, item.height)) } for (var i = 0; i < item.children.length; ++i) visit(item.children[i]) } if (obstacleRoot) visit(obstacleRoot); return found }
    function safePerch(x, card, blocks) { var y = cardTop(card) - footOffset, body = Qt.rect(x, y, bodyWidth, footOffset), tail = Qt.rect(x + (card === reviewerCard ? 55 : 22) * foxScale, y + 70 * foxScale, 18 * foxScale, 57 * foxScale); for (var i = 0; i < blocks.length; ++i) if (overlaps(body, blocks[i]) || overlaps(tail, blocks[i])) return false; return true }
    function findPerch(card) { if (!card) return null; var blocks = obstacles(), first = cardLeft(card), last = Math.max(first, cardRight(card) - bodyWidth); for (var x = first; x <= last; x += 4) if (safePerch(x, card, blocks)) return x; return safePerch(last, card, blocks) ? last : null }
    function startPerch() { var preferred = activity === "stroll" && strollCard ? strollCard : randomSource() < 0.5 ? builderCard : reviewerCard, card = preferred, x = findPerch(card)
        if (x === null) { card = preferred === builderCard ? reviewerCard : builderCard; x = findPerch(card) } if (x === null) { startStroll(); return }
        activity = "perch"; lastActivity = "perch"; perchCard = card; perchCardName = card.objectName; foxX = x; foxY = cardTop(card) - footOffset; foxPose = "perch"; foxMoving = false; foxFacing = card === builderCard ? 1 : -1; perchRemaining = 5000 + Math.floor(randomSource() * 15001) }
    function startStroll() { var fromPerch = activity === "perch" && perchCard; strollCard = fromPerch ? perchCard : builderCard; if (!strollCard) return
        strollDirection = strollCard === builderCard ? 1 : -1; var first = cardLeft(strollCard), last = Math.max(first, cardRight(strollCard) - bodyWidth)
        foxX = fromPerch ? Math.max(first, Math.min(foxX, last)) : strollDirection > 0 ? first : last; foxY = cardTop(strollCard) - footOffset; foxFacing = strollDirection; activity = "stroll"; lastActivity = "stroll"; perchCard = null; perchCardName = ""; foxPose = "walk"; foxMoving = true; jumpDuration = 0 }
    function chooseActivity() { if (!canAnimate) { rest(); return } var next = randomSource() < 0.5 ? "stroll" : "perch"; if (next === lastActivity) next = next === "stroll" ? "perch" : "stroll"; if (next === "perch") startPerch(); else startStroll() } function rest() { activity = "rest"; foxPose = "sit"; foxMoving = false; jumpDuration = 0; perchCard = null; perchCardName = ""; foxFacing = 1; if (homeAnchor) { var p = homeAnchor.mapToItem(root, 0, 0); foxX = p.x; foxY = p.y } } function startJump() { var other = strollCard === builderCard ? reviewerCard : builderCard; jumpStartX = foxX; jumpEndX = strollDirection > 0 ? cardLeft(other) : cardRight(other) - bodyWidth; jumpBaseY = foxY; jumpElapsed = 0; jumpDuration = Math.max(200, Math.abs(jumpEndX - jumpStartX) / runSpeed * 1000); foxPose = "jump"; foxMoving = false }
    function advanceJump(milliseconds) { jumpElapsed += milliseconds; var t = Math.min(1, jumpElapsed / jumpDuration), other = strollCard === builderCard ? reviewerCard : builderCard, endY = cardTop(other) - footOffset; foxX = jumpStartX + (jumpEndX - jumpStartX) * t; foxY = jumpBaseY + (endY - jumpBaseY) * t - 4 * 26 * t * (1 - t); if (t === 1) { strollCard = other; jumpDuration = 0; foxY = endY; chooseActivity() } }
    function advance(milliseconds) { if (activity === "perch") { perchRemaining -= milliseconds; if (perchRemaining <= 0) chooseActivity(); return } if (activity !== "stroll") return
        if (jumpDuration > 0) { advanceJump(milliseconds); return } var target = strollDirection > 0 ? cardRight(strollCard) - bodyWidth : cardLeft(strollCard), travel = walkSpeed * milliseconds / 1000
        if (travel < Math.abs(target - foxX)) { foxX += strollDirection * travel; return }
        foxX = target; if (Math.abs(cardTop(builderCard) - cardTop(reviewerCard)) < 1) startJump(); else chooseActivity() }
    function snapToEdge() { snapPending = false; if (!canAnimate || activity === "rest") return
        if (activity === "perch" && perchCard) { var x = findPerch(perchCard); if (x === null) { startPerch(); return } foxX = x; foxY = cardTop(perchCard) - footOffset } else if (activity === "stroll" && strollCard) { jumpDuration = 0; foxPose = "walk"; foxMoving = true; foxX = Math.max(cardLeft(strollCard), Math.min(foxX, cardRight(strollCard) - bodyWidth)); foxY = cardTop(strollCard) - footOffset } }
    function scheduleSnap() { if (!ready || snapPending) return; snapPending = true; Qt.callLater(snapToEdge) }
    onNowChanged: { var elapsed = now - handledNow; handledNow = now; if (elapsed > 0 && canAnimate) advance(elapsed) }
    onCanAnimateChanged: if (ready) { if (canAnimate) chooseActivity(); else rest() }
    onWidthChanged: scheduleSnap(); onHeightChanged: scheduleSnap()
    Component.onCompleted: { ready = true; if (canAnimate) chooseActivity(); else rest() }
    Timer { interval: 33; repeat: true; running: root.clockRunning; onTriggered: root.now += interval }
    Connections { target: root.builderCard; function onXChanged() { root.scheduleSnap() } function onYChanged() { root.scheduleSnap() } function onWidthChanged() { root.scheduleSnap() } function onHeightChanged() { root.scheduleSnap() } } Connections { target: root.reviewerCard; function onXChanged() { root.scheduleSnap() } function onYChanged() { root.scheduleSnap() } function onWidthChanged() { root.scheduleSnap() } function onHeightChanged() { root.scheduleSnap() } }
    Kitsune { objectName: "homeKitsune"; x: root.foxX; y: root.foxY; width: 96; height: 86; scale: root.foxScale; transformOrigin: Item.TopLeft; pose: root.foxPose; facing: root.foxFacing; moving: root.foxMoving; motionEnabled: root.motionEnabled; active: root.canAnimate }
}
