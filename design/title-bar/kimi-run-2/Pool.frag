#version 440
// Black water seen almost along its surface. A slow swell catches two lamps; one falling drop sends rings through them.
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
const float LOOP = 32.0;
const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);

vec2 impact() { return vec2(size.x * 0.63, 12.0); }

float height(vec2 p) {
    float t = clock * TAU / LOOP;
    float h = 1.8 * sin(p.x * 0.008 + p.y * 0.035 + t);
    h += 0.9 * sin(p.x * 0.017 - p.y * 0.080 - 2.0 * t + 0.7);
    h += 0.5 * sin(p.x * 0.004 + p.y * 0.30 + 3.0 * t);

    // The front slows as it travels. Three broad rings die away completely before the next drop.
    float age = mod(clock - 8.2 + LOOP, LOOP);
    float radius = 42.0 * sqrt(age);
    float r = length((p - impact()) * vec2(1.0, 1.65));
    float envelope = smoothstep(0.0, 0.7, age) * (1.0 - smoothstep(12.0, 20.0, age));
    envelope *= exp(-age / 12.0);
    float packet = exp(-pow((r - radius) / 24.0, 2.0));
    h += 2.5 * sin((r - radius) * 0.45) * packet * envelope;
    return h;
}

vec3 lamps(vec2 p) {
    vec2 e = vec2(0.75, 0.0);
    vec2 slope = vec2(height(p + e.xy) - height(p - e.xy),
                      height(p + e.yx) - height(p - e.yx)) / 1.5;
    // The vertical slope is amplified by the low viewpoint.
    vec3 n = normalize(vec3(-slope.x * 0.35, -slope.y * 1.10, 1.0));
    vec3 r = reflect(vec3(0.0, -0.30, -0.95), n);
    float warm = exp(-pow((r.y + 0.30) / 0.085, 2.0)) * exp(-pow(r.x / 0.62, 2.0));
    float hot = pow(warm, 5.0);
    float cool = exp(-pow((r.y - 0.12) / 0.20, 2.0)) * exp(-pow((r.x + 0.35) / 0.42, 2.0));
    vec3 light = warm * SAFFRON * 0.48 + hot * vec3(1.0, 0.68, 0.32) * 0.22;
    light += cool * vec3(0.035, 0.045, 0.17) * 0.65;
    return light + vec3(0.006, 0.007, 0.010);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    // A long warm window and a dim indigo lamp, both reflected rather than painted on the water.
    vec3 light = lamps(p);

    float stage = 1.0 - smoothstep(24.0, 67.0, p.y);
    vec3 night = mix(vec3(0.012, 0.012, 0.013), page.rgb, smoothstep(24.0, 67.0, p.y));
    vec3 colour = night + light * stage;

    // One drop falls under gravity from beyond the top edge. It is gone when the ring is born.
    float fall = mod(clock - 6.0 + LOOP, LOOP);
    if (fall < 2.2) {
        float u = fall / 2.2;
        vec2 at = vec2(impact().x, mix(-20.0, impact().y, u * u));
        vec2 q = (p - at) / vec2(4.8, 8.5);
        q.x *= 1.0 + 0.20 * q.y;
        float d = (length(q) - 1.0) * 4.8;
        float inside = 1.0 - smoothstep(-0.75, 0.75, d);
        vec3 dn = normalize(vec3(q, sqrt(max(1.0 - dot(q, q), 0.001))));
        float glint = pow(max(dot(dn, normalize(vec3(-0.42, -0.48, 0.76))), 0.0), 28.0);
        float rim = pow(1.0 - dn.z, 2.0);
        vec3 drop = night * 0.55 + lamps(p - dn.xy * 18.0) * 0.55 + vec3(0.018, 0.020, 0.028);
        drop += SAFFRON * rim * 0.24 + vec3(1.0, 0.78, 0.48) * glint * 0.65;
        drop += vec3(0.020, 0.025, 0.080) * rim * 0.35;
        colour = mix(colour, drop, inside);
    }

    float buttons = smoothstep(size.x - 175.0, size.x - 138.0, p.x) * (1.0 - smoothstep(30.0, 38.0, p.y));
    float shade = max(smoothstep(32.0, 37.0, p.y), buttons);
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), shade);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
