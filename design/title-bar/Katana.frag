#version 440
// The title bar is a katana, edge up. The edge that meets the dark is a dragon's back: uneven scales that lean
// back, catch the lamp on their rims and warm up one by one. The blade is longer than the window: no point, no handle.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;       // seconds
    vec2 size;         // the band in pixels
    vec4 page;         // the colour of the page under it
};

const float TAU = 6.2831853;
const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);

const float LOOP = 32.0;

float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
float soft(float x) {
    float i = floor(x), f = fract(x);
    return mix(hash(i), hash(i + 1.0), f * f * (3.0 - 2.0 * f));
}

// The dragon breathes, six times in a loop: a slow swell that runs along its back.
float breath(float x) {
    float b = 0.5 + 0.5 * sin(clock * TAU * 6.0 / LOOP - x * 0.011);
    return b * b * (3.0 - 2.0 * b);
}

// How hot a scale is: embers that wander along the back, and a little more with every breath.
float heat(float x, float seed) {
    float t = clock * TAU / LOOP;
    float at = size.x * (0.44 + 0.34 * sin(t));
    float near = exp(-pow((x - at) / 170.0, 2.0));
    float far = exp(-pow((x - size.x * (0.40 - 0.36 * sin(t + 0.9))) / 100.0, 2.0)) * 0.6;
    float b = breath(x);
    float ember = (near + far) * (0.50 + 0.30 * sin(t * 4.0 + seed * TAU) + 0.45 * b);
    // The skin holds its breath while the edge lights up.
    float a = mod(clock - 8.0, LOOP * 0.5);
    float hush = 1.0 - 0.62 * smoothstep(-0.0, 1.2, a) * smoothstep(7.0, 5.0, a);
    return clamp((ember + b * (0.10 + 0.34 * seed * seed)) * hush + 0.03, 0.0, 1.0);
}

// Every 16 seconds the edge lights up from one end to the other, scale by scale, and cools down behind.
float run(float x) {
    float a = mod(clock - 8.0, LOOP * 0.5) / 6.0;
    if (a > 1.0) return 0.0;
    float head = mix(-40.0, size.x + 420.0, a * (0.55 + 0.45 * a));
    float behind = head - x;
    return smoothstep(-22.0, 4.0, behind) * exp(-max(behind, 0.0) / 120.0);
}

// One scale: a pointed shield. Returns how far from its rim (0 at the rim, 1 in the middle).
float shield(vec2 p, vec2 half_) {
    p.x = abs(p.x) / half_.x;
    p.y = p.y / half_.y;
    float w = p.y < 0.0 ? 1.0 : pow(max(1.0 - p.y, 0.0), 0.62) * (1.0 + 0.25 * p.y);
    return min(w - p.x, 1.0 - p.y);
}

// The dragon's back: two rows of scales, tips up, the lower row lying on the upper one.
// y counts down from the outline. light is what the lamp gives here. a says how much is covered.
vec4 skin(float x, float y, float light) {
    vec4 c = vec4(0.0);
    for (int row = 0; row < 2; row++) {
        float wide = 21.0;
        float u = x / wide + 0.5 * float(row);
        float id = floor(u) + 71.0 * float(row);
        float mid = (floor(u) + 0.5 - 0.5 * float(row)) * wide;
        float b = breath(mid);
        float g = run(mid);
        float tall = 8.9 - 2.8 * hash(id + 5.0) + 2.2 * max(b, g);  // no two alike, and they rise with the breath
        vec2 q = vec2((fract(u) - 0.5) * wide, 11.4 + float(row) * 3.4 - y);
        q.x += (0.62 - 0.30 * b) * max(q.y, 0.0);                             // they lean back
        float d = shield(q, vec2(11.6, tall));
        if (d <= 0.0) continue;
        float h = heat(mid, hash(id));
        float dome = clamp(d * 1.4, 0.0, 1.0);
        vec2 n = vec2(q.x / 10.5, q.y / tall);
        float lamp = smoothstep(0.60, 0.05, length((n - vec2(-0.18, 0.50)) * vec2(0.6, 1.5)));
        float in_ = max(d - 0.10, 0.0);                          // the rim glows just inside the smoothed outline
        float rim = exp(-in_ * 8.0);
        float crisp = exp(-in_ * 22.0);
        vec3 plate = vec3(0.012, 0.011, 0.013) + lamp * dome * vec3(0.11, 0.094, 0.088) * (0.4 + 1.3 * light);
        plate += vec3(0.62, 0.55, 0.50) * crisp * (0.10 + 1.25 * light) * (0.75 + 0.5 * hash(id + 2.0));
        plate += SAFFRON * rim * (0.03 + 1.05 * h * h) + vec3(1.0, 0.62, 0.22) * crisp * h * h * h;
        plate += SAFFRON * 0.16 * h * (1.0 - 0.7 * dome);
        plate += (SAFFRON * (1.25 * rim + 0.16) + vec3(1.0, 0.76, 0.46) * crisp * 1.2 * g) * g;
        c = mix(c, vec4(plate, 1.0), smoothstep(0.0, 0.13, d) * smoothstep(-2.5, 1.0, q.y));
    }
    return c;
}

// What a polished flat mirrors along its length. A flat face shows a long stretched lamp.
vec3 mirror(float u) {
    float key = smoothstep(0.22, 0.48, u) * smoothstep(0.74, 0.50, u);
    float thin = smoothstep(0.78, 0.86, u) * smoothstep(0.94, 0.86, u);
    float cold = smoothstep(-0.55, -0.15, u) * smoothstep(0.25, -0.05, u);
    return key * vec3(0.62, 0.55, 0.50) + thin * vec3(0.36, 0.30, 0.26) + cold * vec3(0.05, 0.06, 0.16);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float t = clock * TAU / LOOP;
    float back = size.y - 2.0;
    // Behind the window buttons the blade goes on, but in the shade.
    float shade = smoothstep(size.x - 215.0, size.x - 135.0, p.x) * smoothstep(38.0, 30.0, p.y);
    float s = p.x / size.x;
    float bow = 5.0 * (s - 0.45) * (s - 0.45);
    float edge = 1.2 + bow;
    float ridge = 31.0 + bow;
    float depth = p.y - edge;                                   // how far below the cutting edge
    float temper = 18.6 + 3.2 * (soft(p.x * 0.030) - 0.5) + 3.0 * (soft(p.x * 0.085 + 7.0) - 0.5) + 1.0 * (soft(p.x * 0.27) - 0.5);
    float grain = (soft(p.x * 0.021 + p.y * 0.9) - 0.5) + 0.5 * (soft(p.x * 0.06 - p.y * 2.3) - 0.5);

    float turn = 0.34 * sin(t) + 0.10 * sin(2.0 * t + 0.6);
    float u = (p.x - size.x * 0.45) / 620.0;
    vec3 bevel = mirror(u * 0.8 - turn * 1.2 + 0.30 + grain * 0.018 + depth * 0.010);
    vec3 flat_ = mirror(u * 0.7 + turn + 0.35 + grain * 0.010 + (p.y - ridge) * 0.006);

    // The bevel, from the edge down to the ridge: hollow, so its light gathers towards the ridge.
    float across = clamp((depth - 11.0) / max(ridge - edge - 11.0, 1.0), 0.0, 1.0);
    vec3 steel = vec3(0.020, 0.021, 0.026) + bevel * (0.30 + 0.45 * across * across);
    float cloud = smoothstep(temper + 1.6, temper - 0.8, depth);
    vec3 frost = vec3(0.080, 0.076, 0.080) * (0.6 + 1.1 * dot(bevel, vec3(0.6))) + bevel * 0.40;
    steel = mix(steel, frost, cloud * 0.88);
    steel += vec3(0.30, 0.27, 0.25) * exp(-pow((depth - temper) / 0.7, 2.0)) * (0.12 + dot(bevel, vec3(0.45)));
    // The broad side below the ridge lies in the shade: the words stand on it.
    vec3 side = vec3(0.013, 0.013, 0.016) + flat_ * 0.13 * mix(1.0, 0.45, smoothstep(ridge, back, p.y));
    steel = mix(steel, side, smoothstep(ridge - 0.5, ridge + 0.7, p.y));
    steel += vec3(0.24, 0.21, 0.20) * exp(-pow((p.y - ridge) / 0.55, 2.0)) * (0.10 + dot(flat_, vec3(0.8)));
    // The scales lie over the steel, throw a shadow on it and light it.
    float glow = heat(p.x, 0.25);
    float under = depth - 12.0;
    steel *= mix(0.35, 1.0, smoothstep(0.0, 4.0, under));
    steel += SAFFRON * 0.30 * glow * exp(-max(under, 0.0) / 4.5);
    float g = run(p.x);
    steel += SAFFRON * 0.62 * g * exp(-max(under, 0.0) / 6.5);
    vec4 scales = skin(p.x, depth, dot(bevel, vec3(0.6)));

    vec3 night = mix(vec3(0.012, 0.012, 0.013), page.rgb, smoothstep(26.0, size.y, p.y));
    float body = smoothstep(9.8, 11.2, depth);
    steel = mix(steel, scales.rgb, scales.a);
    float inside = max(body, scales.a);
    vec3 colour = mix(night, steel, inside);
    // Behind the words and the buttons nothing may be brighter than this, wherever the blade passes.
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), max(smoothstep(32.0, 37.0, p.y), shade)) * mix(1.0, mix(0.62, 1.0, g), shade);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
