import QtQuick
Item {
    id: root; property real phase: 0; width: 20; height: 16; Accessible.ignored: true
    Rectangle { x: 9; y: 5; width: 3; height: 10; radius: 1.5; color: "#5A3B2C" }
    Rectangle { x: 1; y: 2; width: 10; height: 8; radius: 5; color: "#F2B544"; rotation: -25 + Math.sin(root.phase * Math.PI * 2) * 24 }
    Rectangle { x: 10; y: 2; width: 10; height: 8; radius: 5; color: "#F6E3C5"; rotation: 25 - Math.sin(root.phase * Math.PI * 2) * 24 }
}
