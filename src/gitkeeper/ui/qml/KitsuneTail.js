.pragma library

// Her tail as one smooth outline: a line of joints that follow each other in a wave, with fur of the width given at each.
// It leaves her body thin, swells to a full brush and runs out in a curl. The cream part starts at joint `cream`, with tufts.
// `light` is the side that the light falls on: 1 where she would see it on her right, going from the root to the tip.
var full = { lengths: [7, 8, 8.4, 8.4, 8, 8.4, 9], widths: [3.2, 6, 9, 10.8, 10.6, 8.2, 4.2, 0],
    curve: [-22, -9, 1, 13, 20, 21, 12], cream: 4, heading: 180, light: 1 };
var raised = { lengths: [7, 8, 8.4, 8.4, 8, 8.4, 9], widths: [3.2, 6.4, 9.4, 10.9, 10.3, 7.8, 4, 0],
    curve: [-14, 2, 14, 16, 8, -14, -24], cream: 4, heading: 180, light: 1 };
var hanging = { lengths: [5.2, 5.2, 5.3, 5.3, 5.5, 5.6, 6.3, 6.8], widths: [2.2, 5.2, 7.2, 8.2, 8.4, 7.8, 6, 3.3, 0],
    curve: [26, -10, -20, -20, -5, 14, 21, 17], cream: 5, heading: 90, light: 1 };
var curled = { lengths: [9, 9.5, 10, 10.5, 10.5, 10, 9.5, 11], widths: [1.5, 6.5, 9.4, 10.2, 10.2, 9.6, 7.8, 4.4, 0],
    curve: [-8, -30, -28, -20, -14, 2, 16, 20], cream: 5, heading: 90, light: -1 };

// `bend` turns every joint; the wave of `swing` degrees reaches each of them `lag` later than the one before.
function points(kind, bend, swing, lag, phase) {
    var x = 0, y = 0, angle = kind.heading, found = [];
    for (var i = 0; i <= kind.lengths.length; ++i) {
        if (i < kind.lengths.length) angle += kind.curve[i] + bend
            + swing * Math.sin((phase - Math.min(i, kind.lengths.length - 2) * lag) * Math.PI * 2);
        var along = angle * Math.PI / 180;
        found.push({ x: x, y: y, dx: Math.cos(along), dy: Math.sin(along) });
        if (i < kind.lengths.length) { x += found[i].dx * kind.lengths[i]; y += found[i].dy * kind.lengths[i]; }
    }
    return found;
}
function at(point, along, across) {
    return [point.x + point.dx * along - point.dy * across, point.y + point.dy * along + point.dx * across];
}
function text(point) { return point[0].toFixed(2) + " " + point[1].toFixed(2); }
// Cubic curves through all the points, without a corner at any of them.
function through(line) {
    var path = "";
    for (var i = 0; i < line.length - 1; ++i) {
        var a = line[Math.max(0, i - 1)], b = line[i], c = line[i + 1], d = line[Math.min(line.length - 1, i + 2)];
        path += "C" + text([b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6]) + " "
            + text([c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6]) + " " + text(c);
    }
    return path;
}
// She passes through the same few steps again and again, so each outline is worked out once.
var known = {};
function shape(kind, bend, swing, lag, phase) {
    var step = Math.round(phase * 720) / 720, key = [kind.curve, bend, swing, lag, step].join();
    return known[key] || (known[key] = outline(points(kind, bend, swing, lag, step), kind));
}
function outline(line, kind) {
    var end = line.length - 1, start = line[kind.cream], width = kind.widths[kind.cream] * kind.light;
    function side(share) { return line.map((point, i) => at(point, 0, share * kind.light * kind.widths[i])); }
    var left = side(1), right = side(-1).reverse();
    var tufts = [[-6, -0.62], [0.5, -0.34], [-8.5, -0.02], [-0.5, 0.3], [-5.5, 0.66]];
    return {
        // It ends under the cream part, so that no fur is worked out twice.
        fur: "M" + text(left[0]) + through(left.slice(0, kind.cream + 2)) + "L" + text(right[end - kind.cream - 1])
            + through(right.slice(end - kind.cream - 1)) + "Z",
        cream: "M" + text(left[kind.cream]) + through(left.slice(kind.cream)) + through(right.slice(0, end - kind.cream + 1))
            + tufts.map(tuft => "L" + text(at(start, tuft[0], tuft[1] * width))).join("") + "Z",
        shade: "M" + text(left[0]) + through(side(-0.3)) + through(right) + "Z",
        rim: "M" + text(left[1]) + through(left.slice(1, end)),
        tip: Qt.point(line[end].x, line[end].y)
    };
}
