import QtQuick
import QtQuick.Shapes

// Kitsune's face from the front: small in the title bar, large on the launch screen.
// Only her left half is written down, in a 320x320 box around x = 160; the right one is its mirror.
Item {
    id: root

    implicitWidth: 24
    implicitHeight: 24
    property bool detailed: false // light, shade and lines, which only a large face has room for
    property bool smoothed: true
    readonly property real unit: width / 320
    readonly property color fur: "#EC8C49"
    readonly property color furDim: "#DB7438"
    readonly property color light: "#F8B46C"
    readonly property color cream: "#F8E3C1"
    readonly property color creamDim: "#DDB48F"
    readonly property color line: "#7A2E17"
    readonly property color ink: "#2E1A15"
    // Without this the edges show every step.
    layer.enabled: smoothed
    layer.samples: 8

    component Patch: FoxPatch { unit: root.unit }
    component Stroke: FoxPatch {
        property real thick: 4
        unit: root.unit; fillGradient: null; fillColor: "transparent"
        strokeColor: root.ink; strokeWidth: thick * unit
    }
    component Half: Shape {
        property bool mirrored: false
        anchors.fill: parent
        // CPU triangulation only: the curve renderer needs tessellation shaders, which
        // the headless test runner cannot set up.
        preferredRendererType: Shape.GeometryRenderer
        transform: Scale { origin.x: root.width / 2; xScale: mirrored ? -1 : 1 }
    }
    component PlainHalf: Half {
        Patch { // ear and head
            from: "#F2975A"; to: root.furDim; lit: 20; dim: 300
            d: "M161 77C148 77 137 78 126 80C112 62 96 44 78 27C64 15 50 6 42 5C31 4 26 14 23 27C19 48 19 72 23 92C26 110 31 132 38 152C31 170 20 186 2 198C10 206 18 213 28 217L10 223C25 239 42 249 60 255C82 261 98 266 108 278C122 298 140 316 161 316Z"
        }
        Patch { from: "#5A3426"; d: "M92 42C84 32 66 16 42 5C31 4 26 14 23 27C19 48 19 68 21 86L36 92L70 70Z" }
        Patch { from: root.cream; to: root.creamDim; lit: 30; dim: 140; d: "M43 30C33 50 32 76 36 98C39 114 44 126 51 138C60 124 76 110 94 102C84 72 66 46 43 30Z" }
        Patch { // cheek, lips and chin
            from: root.cream
            d: "M2 198C22 205 44 208 62 210L54 200C76 204 92 214 110 224C126 234 134 250 138 268L161 276L161 316C140 316 122 298 108 278C98 266 82 261 60 255C42 249 25 239 10 223L28 217C18 213 10 206 2 198Z"
        }
        Patch { from: root.ink; d: "M66 168C84 160 112 162 124 180C130 190 132 202 131 218C124 208 114 206 104 204C86 200 76 186 66 168Z" }
        Patch { from: root.ink; d: "M161 250C144 250 134 255 134 264C135 276 148 285 161 286Z" }
    }
    component DetailedHalf: Half {
        Patch { // left open in the middle, where the halves meet, so that no line runs down her face
            from: root.fur; to: root.furDim; lit: 80; dim: 260; strokeColor: root.line; strokeWidth: 5 * unit
            d: "M161 76C148 75.5 137 77 126.5 79.5C114 63 100 47 84 31C70 18 55 8 46 5C34 1 29 10 26 22C21 39 20 61 22 79C23 91 27 99 27 107C26 117 27 127 31 136C34 144 37 151 40 156C33 173 22 188 4.5 198.5C12 207 20 214 29 218L12 223C26 238 39 247 56 254C72 260 88 264 103 270C112 275 118 285 128 296C136 305 148 312 161 312"
        }
        Patch { // the dark edge of her ear
            from: "#4A2A20"; to: "#6B3B28"; lit: 0; dim: 84
            d: "M97 44C84 31 70 18 55 9C36 0 31 10 26 22C21 39 20 61 22 78L31 85C30 61 33 37 42 20C54 27 78 52 87 72C92 64 96 54 97 44Z"
        }
        Patch {
            from: root.cream; to: "#E8C79F"; lit: 20; dim: 140
            d: "M42 20C33 35 30 61 32 85C34 107 40 125 50.5 143L60 130C66 124 72 119 77 116L86 107L100 103C92 77 72 43 42 20Z"
        }
        Patch { from: "#C99B78"; d: "M46 36C41 64 45 101 58 130L76 116L61 106L85 106L59 95L76 95L56 77L72 80L56 52L77 64C68 48 57 40 46 36Z" }
        Stroke { thick: 3; d: "M42 20C72 43 92 77 100.5 104" }
        Patch { from: root.light; d: "M161 79C148 78.5 137 80 128 82.5C116 66 104 53 95 44L106 66L124 92C136 87 148 85.5 161 85.5Z" }
        Patch { from: root.light; d: "M47 148C38 171 26 187 7 199C18 199 30 195 40 189L28 191C36 181 42 167 47 148Z" }
        Patch { from: "#90D2602D"; d: "M68 172C84 164 108 167 122 177C136 188 141 219 141 259L137 266C131 245 120 232 108 227C93 215 78 194 68 172Z" }
        Patch { from: "#00F8AE63"; to: "#F8AE63"; lit: 190; dim: 245; d: "M141 212C145 200 152 190 161 184L161 261C153 260 145 262 139 267C141 249 142 230 141 212Z" }
        Patch { // cheek and lips
            from: root.cream
            d: "M7 200C24 206 44 208 67 212L56 204C68 205 76 209 82 212C93 219 103 221 111 226C124 232 134 249 139 267L161 289L161 297C148 301 136 299 126 293C118 285 114 275 103 270C88 264 72 260 56 254C39 247 26 237 15 223L30 218C21 214 13 207 7 200Z"
        }
        Patch { from: root.creamDim; d: "M15 223C38 232 56 236 69 238L48 241C73 247 98 247 111 264L115 279C103 268 88 264 72 260C39 249 26 237 15 223ZM9 201C18 207 28 210 43 216L30 218C21 214 13 207 9 201Z" }
        Patch { from: "#EBCDA5"; d: "M133 300C148 302 155 300 161 297L161 310C150 311 141 307 133 300Z" }
        Stroke { d: "M110 266C116 279 122 291 134 297C144 300 154 298 160 294L160 287" }
        Patch { from: root.ink; d: "M161 259C148 259 140 262 140 270C140 279 151 287 161 287Z" }
        Patch { from: "#7D594C"; d: "M147 267C152 265 156 264.5 161 264.5L161 269C155 269 150 268.5 147 267Z" }
        Patch { from: root.ink; d: "M78 176C90 173 110 171 120 181C128 190 132 205 132 218C128 209 122 207 114 206.5C103 206 95 203 89 192C86 184 84 179 78 176Z" }
        Patch { from: "#7E4526"; to: "#B8733F"; lit: 180; dim: 203; d: "M90 182C99 180 114 179 120 190C123 197 123 202 118 203C110 204 100 203 95 196C91 190 90 186 90 182Z" }
        Patch { from: root.ink; d: "M98.5 190a10 12 0 1 0 20 0a10 12 0 1 0 -20 0Z" }
        Patch { from: root.cream; d: "M115 156C116 150 125 152 130 158C136 164 137 171 133 173C126 174 114 164 115 156Z" }
    }

    Loader {
        anchors.fill: parent
        sourceComponent: root.detailed ? large : small
    }
    Component {
        id: small
        Item {
            PlainHalf {}
            PlainHalf { mirrored: true }
            Shape { // her mark, larger than life, or it could not be seen
                anchors.fill: parent
                preferredRendererType: Shape.GeometryRenderer
                Patch { from: "#FFD45E"; d: "M160 86L183 125L160 164L137 125Z" }
            }
        }
    }
    Component {
        id: large
        Item {
            DetailedHalf {}
            DetailedHalf { mirrored: true }
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.GeometryRenderer
                Patch { from: "#FFD365"; to: "#EFB044"; lit: 112; dim: 166; d: "M160 110L175 138.5L160 166L145 138.5Z" }
                Patch { from: "white"; d: "M101 187a3.6 3.6 0 1 0 7.2 0a3.6 3.6 0 1 0 -7.2 0ZM204 187a3.6 3.6 0 1 0 7.2 0a3.6 3.6 0 1 0 -7.2 0Z" }
            }
        }
    }
}
