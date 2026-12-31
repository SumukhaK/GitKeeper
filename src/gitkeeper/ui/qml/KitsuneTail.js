.pragma library

// Her tail as one smooth outline: a line of joints that follow each other in a wave, with fur of the width given at each.
// The last joint is the pointed end. The cream part starts at joint `cream`, with three tufts.
var full = { lengths: [7.4, 8.4, 8.4, 8.4, 7.9, 8.5, 8.5], widths: [3.4, 5.8, 7.8, 8.9, 8.8, 7, 3.9, 0],
    curve: [0, -6, -6, 0, 8, 12, 8], cream: 4, heading: 180 };
var hanging = { lengths: [6.6, 6.6, 6.6, 6.6, 6.6, 6.6, 7.4, 7.7], widths: [4, 5.6, 7, 8, 8.4, 7.9, 6.4, 3.7, 0],
    curve: [0, 4, 4, 0, -5, -6, -3, 0], cream: 5, heading: 90 };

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
    var step = Math.round(phase * 720) / 720, key = [kind.heading, bend, swing, lag, step].join();
    return known[key] || (known[key] = outline(points(kind, bend, swing, lag, step), kind));
}
function outline(line, kind) {
    var end = line.length - 1, start = line[kind.cream], width = kind.widths[kind.cream];
    var left = line.map((point, i) => at(point, 0, kind.widths[i])), right = line.map((point, i) => at(point, 0, -kind.widths[i])).reverse();
    var tufts = [[-5, -0.55], [1.5, -0.2], [-6.5, 0.15], [1, 0.45], [-4, 0.75]];
    return {
        // It ends under the cream part, so that no fur is worked out twice.
        fur: "M" + text(left[0]) + through(left.slice(0, kind.cream + 2)) + "L" + text(right[end - kind.cream - 1])
            + through(right.slice(end - kind.cream - 1)) + "Z",
        cream: "M" + text(left[kind.cream]) + through(left.slice(kind.cream)) + through(right.slice(0, end - kind.cream + 1))
            + tufts.map(tuft => "L" + text(at(start, tuft[0], tuft[1] * width))).join("") + "Z",
        tip: Qt.point(line[end].x, line[end].y)
    };
}
