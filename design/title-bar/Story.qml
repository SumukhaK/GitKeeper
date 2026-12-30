import QtQuick

// The whole round on one clock, short enough for a film: fire, forge, katana, rain, water, and dry again.
// Not for the app: there TitleBand.qml does this, with minutes instead of seconds.
Item {
    id: root
    property real clock: 0
    property color page: "#0E0E0D"
    readonly property var plan: [                  // style, when it starts, how it goes to the next, for how long
        { from: 0, to: 6, a: 0, b: 0, kind: 0 },
        { from: 6, to: 14, a: 0, b: 1, kind: 1 },
        { from: 14, to: 31, a: 1, b: 1, kind: 0 },
        { from: 31, to: 39, a: 1, b: 2, kind: 2 },
        { from: 39, to: 53, a: 2, b: 2, kind: 0 },
        { from: 53, to: 57, a: 2, b: 0, kind: 3 }]
    readonly property real loopSeconds: 57
    readonly property real stillAt: 10
    readonly property var now: plan.find(s => (clock % loopSeconds) < s.to) ?? plan[0]
    readonly property bool changing: now.a !== now.b
    readonly property real t: clock % loopSeconds
    property var at: [t > 50 ? t - 53 + 0.6 : t + 4.6, t - 13.5 + 8, t - 31]
    Breath { id: fire; anchors.fill: parent; visible: root.now.a === 0 || root.now.b === 0; clock: Math.max(0, root.at[0]) % 28; page: root.page }
    Katana { id: katana; anchors.fill: parent; visible: root.now.a === 1 || root.now.b === 1; clock: (root.at[1] + 32) % 32; page: root.page }
    Water { id: water; anchors.fill: parent; visible: root.now.a === 2 || root.now.b === 2; clock: (root.at[2] + 48) % 24; page: root.page }
    readonly property var styles: [fire, katana, water]
    ShaderEffectSource { id: before; sourceItem: root.styles[root.now.a]; hideSource: true; visible: false }
    ShaderEffectSource { id: after; sourceItem: root.styles[root.now.b]; hideSource: true; visible: false }
    ShaderEffect {
        anchors.fill: parent
        property var before: before
        property var after: after
        property real seconds: root.now.to - root.now.from
        property real progress: root.changing ? (root.t - root.now.from) / seconds : 0
        property real kind: root.now.kind
        readonly property size size: Qt.size(width, height)
        blending: false
        fragmentShader: "Change.frag.qsb"
    }
}
