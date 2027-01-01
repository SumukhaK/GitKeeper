import QtQuick

// A flip book of one of her poses. While she moves through it for the first time, every step is kept as a picture;
// after that the pictures are shown, and none of her many parts has to be worked out or drawn again.
Item {
    id: root
    required property Item fox
    property int count: 0
    property int frame: 0
    property bool usable: false // she is in this pose, and nothing else about her moves
    property var look: null // what the pictures depend on besides the pose
    readonly property bool wanted: usable && GraphicsInfo.api !== GraphicsInfo.Software
    property bool showing: false
    property var page: null
    width: 96; height: 86

    function turn() {
        if (page) page.visible = false
        page = wanted ? pages.itemAt(frame) : null
        if (page) { page.visible = true; if (!page.kept) page.keep() }
        showing = page !== null && page.kept
    }
    // If she turns round before a picture is made, it may show either side: she draws this step herself instead.
    function drop() { if (page && !page.kept) { page.visible = false; page = null } }
    Connections { target: root.fox; function onFacingChanged() { root.drop() } }
    onFrameChanged: turn()
    onWantedChanged: turn()
    Component.onCompleted: turn()
    onLookChanged: {
        for (var i = 0; i < pages.count; ++i) {
            var old = pages.itemAt(i)
            if (old) { old.kept = false; old.source = "" } // or her old look lies over her until the new picture is made
        }
        turn()
    }
    // The room that she and her tails take in any of these poses. Only this one source is tied to her: a tie for each
    // picture made the memory grow with everything she did.
    ShaderEffectSource {
        id: camera
        x: -48; y: -24; width: 192; height: 156
        sourceRect: Qt.rect(x, y, width, height)
        sourceItem: root.wanted && !root.showing ? root.fox : null
        visible: false
    }
    Repeater {
        id: pages
        model: root.count
        Image {
            id: picture
            property bool kept: false
            property int facing: 1
            function keep() {
                var side = root.fox.facing, look = root.look
                camera.grabToImage(function(result) {
                    // Too late if she has moved on meanwhile: then the next round keeps it.
                    if (root.page !== picture || root.fox.facing !== side || root.look !== look) return
                    facing = side; source = result.url; kept = true; root.showing = true
                }, Qt.size(width * Screen.devicePixelRatio, height * Screen.devicePixelRatio))
            }
            x: camera.x; y: camera.y; width: camera.width; height: camera.height
            visible: false; cache: false
            transform: Scale { origin.x: 96; xScale: root.fox.facing * picture.facing }
        }
    }
}
