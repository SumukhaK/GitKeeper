"use strict";

var gaits = {
    walk: {
        duration: 0.84,
        stride: 19,
        lift: 4.5,
        duty: 0.62,
        phases: [0, 0.25, 0.5, 0.75]
    },
    run: {
        duration: 0.40,
        stride: 31,
        lift: 8.5,
        duty: 0.40,
        phases: [0, 0.55, 0.12, 0.67]
    },
    trot: {
        duration: 0.44,
        stride: 20,
        lift: 9,
        duty: 0.62,
        phases: [0, 0.5, 0.5, 0]
    }
};

function paw(phase, stride, lift, duty) {
    phase = phase - Math.floor(phase);
    if (phase <= duty) {
        return { x: stride * (0.5 - phase / duty), y: 0 };
    }
    var swing = (phase - duty) / (1 - duty);
    return {
        x: stride * (swing - 0.5),
        y: -lift * Math.sin(Math.PI * swing)
    };
}

function joints(hipX, hipY, pawX, pawY, bend) {
    var upper = 12;
    var lower = 12.5;
    var dx = pawX - hipX;
    var dy = pawY - hipY;
    var distance = Math.sqrt(dx * dx + dy * dy);
    var hipCosine = (upper * upper + distance * distance - lower * lower)
        / (2 * upper * distance);
    var kneeCosine = (distance * distance - upper * upper - lower * lower)
        / (2 * upper * lower);
    var hipOffset = Math.acos(Math.max(-1, Math.min(1, hipCosine)));
    var kneeAngle = Math.acos(Math.max(-1, Math.min(1, kneeCosine)));
    var degrees = 180 / Math.PI;
    return {
        hip: (-Math.atan2(dx, dy) - bend * hipOffset) * degrees,
        knee: bend * kneeAngle * degrees
    };
}
