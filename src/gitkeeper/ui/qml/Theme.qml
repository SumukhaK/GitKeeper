import QtQuick

QtObject {
    // Sumi (ink) and washi (paper): the grounds, the lines and the text.
    readonly property color canvas: "#0E0E0D"
    readonly property color s1: "#161615"
    readonly property color s2: "#1E1E1C"
    readonly property color s3: "#262624"
    readonly property color hairline: "#2A2927"
    readonly property color controlLine: "#6A665E"
    readonly property color ink: "#ECE7DC"
    readonly property color ink2: "#A9A398"
    readonly property color ink3: "#8A857B"

    // Colours that carry a meaning, and the names to use them by.
    readonly property color shu: "#E4633F"
    readonly property color matcha: "#9DBB86"
    readonly property color kincha: "#D2AE5B"
    readonly property color beni: "#EC7B70"
    readonly property color working: matcha
    readonly property color needsYou: shu
    readonly property color waiting: kincha
    readonly property color problem: beni
    readonly property color workingEdge: "#4C5C40"
    readonly property var repoHues: ["#8DA6DB", "#B3A5DC", "#78BFC0", "#E0A7B0"]

    // The names from before, so that every page follows the palette.
    readonly property color surface: s1
    readonly property color raised: s2
    readonly property color hover: s3
    readonly property color text: ink
    readonly property color textStrong: ink
    readonly property color muted: ink2
    readonly property color mutedSoft: ink2
    readonly property color dim: ink3
    readonly property color pass: matcha
    readonly property color fail: beni

    readonly property color inset: canvas
    readonly property color hairlineSoft: s3
    readonly property color buttonLine: hairline
    readonly property color buttonText: ink
    readonly property color ghostText: ink2
    readonly property color accent: "#FF6B2C"
    readonly property color accentInk: "#100A07"
    readonly property color passInk: "#07130A"

    readonly property color chipAccentFill: "#17FF6B2C"
    readonly property color chipAccentStroke: "#52FF6B2C"
    readonly property color chipPassFill: Qt.alpha(matcha, 0.08)
    readonly property color chipPassStroke: Qt.alpha(matcha, 0.32)
    readonly property color chipFailFill: Qt.alpha(beni, 0.09)
    readonly property color chipFailStroke: Qt.alpha(beni, 0.34)

    readonly property int space4: 4
    readonly property int space8: 8
    readonly property int space12: 12
    readonly property int space16: 16
    readonly property int space20: 20
    readonly property int space24: 24
    readonly property int space32: 32
    readonly property int space48: 48

    readonly property int radius: 9
    readonly property int radiusSmall: 6
    readonly property int radiusChip: 6
    readonly property int radiusControl: 8
    readonly property int radiusCard: 12
    readonly property int radiusDialog: 14

    readonly property int fontDisplay: 28
    readonly property int fontTitle: 20
    readonly property int fontHeading: 16
    readonly property int fontBody: 14
    readonly property int fontCaption: 12
    readonly property string sans: installed("Segoe UI Variable Text", "Segoe UI")
    readonly property string mono: installed("Cascadia Mono", "Consolas")

    function installed(family: string, fallback: string): string {
        return Qt.fontFamilies().includes(family) ? family : fallback
    }
}
