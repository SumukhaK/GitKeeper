"use strict";

function route(from, to, lines, random, body) {
    var steps = [];
    var current = { x: from.x, y: from.y };
    var currentLineId = null;
    var clear = 0.9 * body; // a hop takes her whole body off the line she stands on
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

            var minimumX = line.x + 0.15 * line.width;
            var maximumX = line.x + 0.95 * line.width;
            var x = Math.max(minimumX, Math.min(maximumX, current.x + direction * 36));
            var dx = x - current.x;
            if (Math.hypot(dx, dy) > 130) {
                continue;
            }

            var vertical = Math.abs(dy);
            var horizontal = Math.abs(dx);
            if (best === null || vertical < best.vertical
                    || (vertical === best.vertical && (horizontal < best.horizontal
                    || (horizontal === best.horizontal && line.id < best.line.id)))) {
                best = { line: line, x: x, vertical: vertical, horizontal: horizontal };
            }
        }

        if (best === null) {
            steps.push({ kind: "jump", x: to.x, y: to.y, lineId: null });
            return steps;
        }

        current = { x: best.x, y: best.line.y };
        currentLineId = best.line.id;
        clear = body + best.line.height;
        steps.push({ kind: "step", x: current.x, y: current.y, lineId: currentLineId });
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
