"use strict";

function route(from, to, lines, random, fox) {
    fox = fox || { body: 0, left: 0, right: 0, least: -Infinity, most: Infinity, leap: 130 };
    var steps = [];
    var current = { x: from.x, y: from.y };
    var currentLineId = null;
    var clear = 0.9 * fox.body; // a hop takes her whole body off the line she stands on
    var direction = random() < 0.5 ? -1 : 1;
    var runRemaining = 3 + Math.floor(random() * 2);

    while (current.y !== to.y) {
        var best = null;
        var goalDelta = to.y - current.y;

        for (var i = 0; i < lines.length; ++i) {
            var line = lines[i];
            if (line.id === currentLineId || line.visible === false
                    || !Number.isFinite(line.x) || !Number.isFinite(line.y)
                    || !Number.isFinite(line.width) || !Number.isFinite(line.height)
                    || line.width <= 0) {
                continue;
            }

            var dy = line.y - current.y;
            if (dy * goalDelta <= 0 || Math.abs(dy) > Math.abs(goalDelta) || Math.abs(dy) < clear) {
                continue;
            }

            // all paws on the text, the whole drawing on the page
            var minimumX = Math.max(fox.least, line.x + 0.15 * line.width - fox.right, line.x - fox.left);
            var maximumX = Math.min(fox.most, line.x + 0.95 * line.width - fox.left, line.x + line.width - fox.right);
            if (minimumX > maximumX) continue;
            var x = Math.max(minimumX, Math.min(maximumX, current.x + direction * 36));
            var dx = x - current.x;
            if (Math.hypot(dx, dy) > (steps.length || Math.abs(dy) > 130 ? 130 : fox.leap)) {
                continue;
            }

            var vertical = Math.abs(dy);
            var horizontal = Math.abs(dx);
            if (best === null || vertical < best.vertical
                    || (vertical === best.vertical && (horizontal < best.horizontal
                    || (horizontal === best.horizontal && line.id < best.line.id)))) {
                best = { line: line, x: x, vertical: vertical, horizontal: horizontal, far: Math.hypot(dx, dy) > 130 };
            }
        }

        if (best === null) {
            steps.push({ kind: "jump", x: to.x, y: to.y, lineId: null });
            return steps;
        }

        current = { x: best.x, y: best.line.y };
        currentLineId = best.line.id;
        clear = fox.body + best.line.height;
        steps.push({ kind: best.far ? "jump" : "step", x: current.x, y: current.y, lineId: currentLineId });
        --runRemaining;
        if (runRemaining === 0) {
            direction = -direction;
            runRemaining = 3 + Math.floor(random() * 2);
        }
    }

    if (current.x !== to.x) {
        steps.push({ kind: "jump", x: to.x, y: to.y, lineId: null });
    }
    return steps;
}
