#version 440
// A blade in the dark, seen very close, with a back of dragon scales that warm up one after another.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;       // seconds
    vec2 size;         // the band in pixels
};

const float TAU = 6.2831853;
const vec3 PAGE = vec3(0.0549, 0.0549, 0.0510);
const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);

const float LOOP = 32.0;

float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
float soft(float x) {
    float i = floor(x), f = fract(x);
    return mix(hash(i), hash(i + 1.0), f * f * (3.0 - 2.0 * f));
}

// Where the breath of heat is: it wanders along the back, gathers and fades.
float heat(float x, float seed) {
    float t = clock * TAU / LOOP;
    float at = size.x * (0.44 + 0.34 * sin(t));
    float near = exp(-pow((x - at) / 150.0, 2.0));
    float far = exp(-pow((x - size.x * (0.40 - 0.36 * sin(t + 0.9))) / 90.0, 2.0)) * 0.55;
    return clamp((near + far) * (0.55 + 0.45 * sin(t * 4.0 + seed * TAU)) + 0.05, 0.0, 1.0);
}

// One scale: a pointed shield. Returns how far from its rim (0 at the rim, 1 in the middle).
float shield(vec2 p, vec2 half_) {
    p.x = abs(p.x) / half_.x;
    p.y = p.y / half_.y;
    float w = p.y < 0.0 ? 1.0 : sqrt(max(1.0 - p.y * p.y * 0.98, 0.0)) * (1.0 - 0.18 * p.y);
    return min(w - p.x, 1.0 - p.y);
}

// The skin: rows of scales, each lying on the row below it.
vec3 skin(vec2 p, float curve) {
    vec3 c = vec3(0.0);
    for (int row = 0; row < 2; row++) {
        float top = curve + 10.0 - float(row) * 7.0;
        float wide = 22.0;
        float u = p.x / wide + 0.5 * float(row);
        float id = floor(u) + 71.0 * float(row);
        vec2 q = vec2((fract(u) - 0.5) * wide, p.y - top + 9.0);
        float d = shield(q, vec2(12.0, 10.5));
        if (d <= 0.0 || q.y < -10.0) continue;
        float h = heat(p.x, hash(id));
        // A domed plate: dark lacquer, a small lamp on its shoulder, ember light along its rim.
        float dome = clamp(d * 1.4, 0.0, 1.0);
        vec2 n = vec2(q.x / 12.0, q.y / 11.0) * (1.0 - 0.4 * dome);
        float lamp = smoothstep(0.55, 0.05, length((n - vec2(-0.26, 0.02)) * vec2(1.0, 2.0)));
        float in_ = max(d - 0.10, 0.0);          // the rim glows just inside the smoothed outline
        float rim = exp(-in_ * 8.0);
        vec3 plate = vec3(0.012, 0.011, 0.012) + lamp * vec3(0.20, 0.165, 0.155) * (0.5 + 0.5 * dome);
        plate += SAFFRON * rim * (0.05 + 1.10 * h * h) + vec3(1.0, 0.62, 0.22) * exp(-in_ * 24.0) * h * h * h;
        plate += SAFFRON * 0.16 * h * (1.0 - 0.7 * dome);
        plate *= mix(0.55, 1.0, smoothstep(-6.0, 2.0, q.y));
        c = mix(c, plate, smoothstep(0.0, 0.13, d));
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
    float tip = size.x - 165.0;
    // A long shallow curve, as a real blade has.
    float s = p.x / tip;
    float curve = 3.2 * (1.0 - 4.0 * (s - 0.5) * (s - 0.5)) - 1.0;
    float back = curve + 9.5;                                   // where the scales end and the steel begins
    float end = clamp((p.x - tip + 64.0) / 64.0, 0.0, 1.0);
    float edge = curve + 23.5 - 24.0 * (1.0 - sqrt(max(1.0 - end * end, 0.0)));               // the cutting edge, sweeping up to the point
    float ridge = mix(curve + 14.5, curve + 3.0, end * end);
    float temper = edge - 4.6 - 1.6 * (soft(p.x * 0.034) - 0.5) - 1.8 * (soft(p.x * 0.105 + 7.0) - 0.5) - 0.7 * (soft(p.x * 0.31) - 0.5);
    float grain = (soft(p.x * 0.021 + p.y * 0.9) - 0.5) + 0.5 * (soft(p.x * 0.06 - p.y * 2.3) - 0.5);

    float turn = 0.34 * sin(t) + 0.10 * sin(2.0 * t + 0.6);
    float u = (p.x - size.x * 0.45) / 620.0;
    vec3 upper = mirror(u * 1.3 + turn + 0.35 + grain * 0.012 + (p.y - back) * 0.006);
    vec3 lower = mirror(u * 0.8 - turn * 1.2 + 0.30 + grain * 0.018 + (p.y - ridge) * 0.012);
    vec3 steel = vec3(0.020, 0.021, 0.026) + mix(upper * 0.42 * smoothstep(back, ridge, p.y), lower * 0.74, smoothstep(ridge - 0.5, ridge + 0.5, p.y));
    // The temper line: clouded steel below it, mirror above.
    float cloud = smoothstep(temper - 0.7, temper + 1.6, p.y);
    vec3 frost = vec3(0.085, 0.080, 0.082) * (0.55 + 0.9 * dot(lower, vec3(0.6))) + lower * 0.45;
    steel = mix(steel, frost, cloud * 0.85);
    steel += vec3(0.30, 0.27, 0.25) * exp(-pow((p.y - temper) / 0.6, 2.0)) * (0.12 + dot(lower, vec3(0.5)));
    steel += vec3(0.24, 0.21, 0.20) * exp(-pow((p.y - ridge) / 0.45, 2.0)) * (0.15 + dot(upper, vec3(0.8)));
    // The scales light the steel beside them.
    float glow = heat(p.x, 0.25) * smoothstep(tip - 30.0, tip - 110.0, p.x);
    steel += SAFFRON * 0.34 * glow * exp(-max(p.y - back, 0.0) / 3.4);
    steel += SAFFRON * 0.55 * glow * exp(-pow((p.y - edge + 0.6) / 0.7, 2.0));

    vec3 night = vec3(0.012, 0.012, 0.013);
    vec3 ground = mix(night, PAGE, smoothstep(26.0, size.y - 6.0, p.y));
    ground += SAFFRON * 0.050 * glow * exp(-max(p.y - edge, 0.0) / 7.0) * smoothstep(tip + 20.0, tip - 60.0, p.x);
    float inBlade = smoothstep(0.55, -0.55, p.y - edge) * smoothstep(tip, tip - 1.5, p.x);
    vec3 colour = mix(ground, steel, inBlade);
    float inSkin = smoothstep(0.5, -0.5, p.y - back - 2.5) * smoothstep(tip - 60.0, tip - 110.0, p.x);
    vec3 scales = skin(p, curve);
    colour = mix(colour, scales, inSkin * smoothstep(0.004, 0.010, scales.b));
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
