#version 440
// Eclipse: the header is the black moon. Its edge rises into the strip, and behind it the sun's corona burns.
// After an idea by Kimi.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;
    vec2 size;
    vec4 page;
};

const float TAU = 6.2831853;
const float LOOP = 40.0;

float hash(vec2 c) { return fract(sin(dot(c, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
// Noise that comes back to where it began after one round.
float turning(vec2 p, float t, float reach) {
    return noise(p + reach * vec2(cos(t), sin(t)));
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float t = clock * TAU / LOOP;

    // The moon's edge: high in the middle, and gone behind the header at both ends.
    float middle = size.x * (0.45 + 0.02 * sin(t));
    float top = 17.5 + 1.5 * sin(t + 1.0);
    float side = (p.x - middle) / (0.50 * size.x);
    float edge = top + 21.0 * side * side + 0.7 * (noise(vec2(p.x * 0.07, 3.0)) - 0.5);
    float h = edge - p.y;                                   // how far above the edge, in pixels
    float s = (p.x - middle) - h * side * 0.8;              // along the edge, fanning out a little

    // The sun passes behind it once in a round, from start to end, and breathes on its way.
    float run = fract(clock / LOOP);
    float sun = mix(-0.12, 1.06, run) * size.x;
    float there = smoothstep(0.0, 0.08, run) * (1.0 - smoothstep(0.70, 0.88, run));
    float close = exp(-pow((p.x - sun) / (0.20 * size.x), 2.0)) * there;
    float breath = 0.85 + 0.15 * sin(5.0 * t);
    float power = (0.26 + 0.95 * close) * breath;

    // The corona: long silky rays, each with its own reach, over a soft glow.
    float fine = turning(vec2(s * 0.085, h * 0.018), 2.0 * t, 0.9);
    float broad = turning(vec2(s * 0.021 + 40.0, h * 0.010), t, 1.1);
    float rays = pow(fine, 1.6) * (0.35 + 1.1 * broad);
    float a = max(h, 0.0);
    float reach = 3.0 + 15.0 * rays;
    float glow = exp(-a / reach);
    vec3 colour = vec3(0.004, 0.004, 0.006);
    colour += power * glow * (0.20 + 0.80 * rays) * mix(vec3(1.0, 0.24, 0.035), vec3(1.0, 0.44, 0.12), exp(-a / 5.0));
    colour += (1.0 - 0.7 * close) * exp(-a / 17.0) * (0.35 + 0.65 * broad) * vec3(0.040, 0.040, 0.120);

    // Flames that stand on the edge, lean over and sink back.
    float tongue = turning(vec2(s * 0.055 + 9.0, a * 0.045 - 3.0), 3.0 * t, 0.8);
    float flame = smoothstep(0.58, 0.86, tongue + 0.10 * close) * exp(-a / 5.5);
    colour += flame * (0.25 + 0.95 * close) * vec3(1.0, 0.34, 0.06);

    // The edge itself: a hairline, broken by the moon's mountains, white-hot only where the sun is.
    float hills = smoothstep(0.18, 0.62, noise(vec2(p.x * 0.16, 11.0)));
    float line = exp(-pow((h - 0.7) / 0.85, 2.0));
    colour += line * mix(vec3(0.42, 0.13, 0.03), vec3(1.0, 0.70, 0.36), min(close * 1.15, 1.0)) * (0.35 + 0.65 * hills) * breath;
    // The last bead of sunlight between two mountains.
    vec2 bead = vec2(p.x - sun, (h - 1.0) * 1.7);
    colour += there * vec3(1.0, 0.74, 0.42) * (0.95 * exp(-dot(bead, bead) / 14.0) + 0.42 * exp(-length(bead) / 13.0));

    // The moon: black, with a breath of the glow on its rim.
    float moon = smoothstep(0.5, -0.6, h);
    vec3 rock = vec3(0.003, 0.003, 0.004) + exp(h / 2.6) * power * vec3(0.10, 0.030, 0.008);
    colour = mix(colour, rock, moon);

    float shade = smoothstep(size.x - 215.0, size.x - 140.0, p.x) * (1.0 - smoothstep(32.0, 40.0, p.y));
    colour *= mix(1.0, 0.5, shade);
    colour = mix(colour, page.rgb, smoothstep(34.0, size.y - 5.0, p.y));
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), max(smoothstep(31.0, 37.0, p.y), shade));
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
