#version 440
// A disc far larger than the window. Only its lower limb enters the sky; the corona belongs to that curved limb.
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
const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);
const vec3 INDIGO = vec3(0.055, 0.065, 0.22);

float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }

void main() {
    vec2 p = qt_TexCoord0 * size;
    float t = clock * TAU / LOOP;
    float radius = max(size.x * 0.72, 420.0);
    float limb = 13.0 + 4.5 * sin(t) + 1.5 * sin(2.0 * t + 0.4);
    vec2 centre = vec2(size.x * (0.50 + 0.022 * sin(t)), limb - radius);
    vec2 q = p - centre;
    float d = length(q) - radius;
    float outside = max(d, 0.0);
    float angle = atan(q.x, max(q.y, 0.001));

    // Adjacent streamers have their own reach and moment, but share the same radial sky.
    float cell = floor((angle + 1.57) * 38.0);
    float seed = hash(cell + 4.0);
    float moment = 0.68 + 0.32 * sin(2.0 * t + seed * TAU);
    float reach = 2.0 + 8.0 * seed;
    float streamer = (0.30 + 0.70 * seed) * moment;
    float core = exp(-outside * 1.25) * (0.32 + 0.68 * streamer);
    float rays = exp(-outside / reach) * streamer;
    float halo = exp(-outside / 11.0) * (0.35 + 0.65 * seed);

    float arc = 0.28 + 0.72 * pow(0.5 + 0.5 * sin(t + 0.35), 2.0);
    float cold = 0.15 + 0.55 * pow(0.5 + 0.5 * sin(t + 3.5), 2.0);
    float rimMask = smoothstep(-0.65, 0.65, d);
    vec3 corona = SAFFRON * (core * 0.72 * arc + rays * 0.15 + halo * 0.035);
    corona += INDIGO * exp(-outside / 2.2) * cold * (0.45 + 0.55 * seed);

    // One low prominence gathers and recedes; it never becomes a separate flare.
    float at = -0.16 + 0.08 * sin(t);
    float swell = pow(0.5 + 0.5 * sin(2.0 * t - 0.8), 2.0);
    float across = exp(-pow((angle - at) / 0.026, 2.0));
    float above = exp(-pow((outside - 1.5 - 3.0 * swell) / 1.8, 2.0));
    corona += SAFFRON * across * above * swell * 0.32;

    float stage = 1.0 - smoothstep(24.0, 67.0, p.y);
    vec3 night = mix(vec3(0.012, 0.012, 0.013), page.rgb, smoothstep(24.0, 67.0, p.y));
    float disc = 1.0 - smoothstep(-0.75, 0.75, d);
    vec3 colour = mix(night, vec3(0.002, 0.002, 0.003), disc * stage);
    colour += corona * rimMask * stage;
    float buttons = smoothstep(size.x - 175.0, size.x - 138.0, p.x) * (1.0 - smoothstep(30.0, 38.0, p.y));
    float shade = max(smoothstep(32.0, 37.0, p.y), buttons);
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), shade);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
