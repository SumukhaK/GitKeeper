#version 440
// Close-up steel, a wavy hamon, and ember-lit dragon scales along the spine.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;
    vec2 size;
};

const float TAU = 6.2831853;
const float LOOP = 32.0;
const vec3 INK = vec3(0.0196);
const vec3 PAGE = vec3(0.0549, 0.0549, 0.0510);
const vec3 SAFFRON = vec3(1.0, 0.4196, 0.1725);

float bladeLength() { return size.x * 0.70; }

vec2 bladeSpace(vec2 p) {
    float t = clock * TAU / LOOP;
    float angle = 0.014 * sin(t) + 0.006 * sin(2.0 * t);
    vec2 d = p - vec2(size.x * 0.10, 14.0);
    float c = cos(angle), s = sin(angle);
    return vec2(c * d.x - s * d.y, s * d.x + c * d.y);
}

float spine(float u) {
    return 1.1 * sin(3.14159265 * clamp(u / bladeLength(), 0.0, 1.0));
}

float bladeDistance(vec2 p) {
    vec2 q = bladeSpace(p);
    float taper = 1.0 - smoothstep(bladeLength() - 58.0, bladeLength(), q.x);
    float side = abs(q.y - spine(q.x)) - 6.0 * taper;
    return max(side, max(-q.x, q.x - bladeLength()));
}

float steelHeight(vec2 p) {
    vec2 q = bladeSpace(p);
    float taper = 1.0 - smoothstep(bladeLength() - 58.0, bladeLength(), q.x);
    float across = (q.y - spine(q.x)) / max(6.0 * taper, 0.8);
    float dome = sqrt(max(0.0, 1.0 - across * across));
    float grain = 0.10 * sin(q.x * 1.7 + q.y * 3.1)
                + 0.06 * sin(q.x * 3.9 - q.y * 1.3);
    return 3.8 * dome * taper + grain * dome;
}

// Overlapping lower arcs read as scale rims, not a row of complete circles.
vec3 scaleRow(vec2 q, float row) {
    float u = q.x + row * 6.5;
    float id = floor(u / 13.0);
    float x = (fract(u / 13.0) - 0.5) * 13.0;
    float y = q.y - spine(q.x) + 5.2 - row * 2.6;
    float d = length(vec2(x / 5.9, (y + 1.1) / 4.0)) - 1.0;
    float lowerArc = smoothstep(-2.8, 0.2, y);
    float rim = exp(-abs(d) * 25.0) * lowerArc;
    float halo = exp(-abs(d) * 6.0) * lowerArc;
    float ends = smoothstep(8.0, 18.0, q.x)
               * (1.0 - smoothstep(bladeLength() - 54.0, bladeLength() - 32.0, q.x));
    float t = clock * TAU / LOOP;
    float heat = pow(0.5 + 0.5 * sin(2.0 * t - id * 0.73 - row * 1.4), 3.0);
    return ends * (rim * SAFFRON * (0.16 + 0.84 * heat)
                 + halo * vec3(0.24, 0.045, 0.008) * heat);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    vec2 q = bladeSpace(p);
    float d = bladeDistance(p);
    float mask = 1.0 - smoothstep(-0.65, 0.65, d);
    vec2 e = vec2(0.65, 0.0);
    vec2 slope = vec2(steelHeight(p + e.xy) - steelHeight(p - e.xy),
                      steelHeight(p + e.yx) - steelHeight(p - e.yx)) / 1.3;
    vec3 n = normalize(vec3(-slope, 1.0));
    vec3 r = reflect(vec3(0.0, 0.0, -1.0), n);

    // Both lamps live in reflected space; turning the steel reveals them.
    float warm = exp(-pow((r.y + 0.42) * 8.0, 2.0))
               * (0.35 + 0.65 * smoothstep(-0.45, 0.35, r.x));
    float cool = pow(clamp(dot(n, normalize(vec3(0.45, 0.25, 0.86))), 0.0, 1.0), 24.0);
    float hard = pow(clamp(dot(n, normalize(vec3(-0.35, -0.55, 0.76))), 0.0, 1.0), 110.0);
    float grain = 0.94 + 0.06 * sin(q.x * 2.4 + q.y * 4.0);
    vec3 steel = vec3(0.018, 0.020, 0.027) * grain;
    steel += warm * SAFFRON * 0.48 + cool * vec3(0.035, 0.045, 0.115);
    steel += hard * vec3(0.925, 0.906, 0.863) * 0.62;

    float hamonY = spine(q.x) + 1.7 + 0.9 * sin(q.x * 0.052) + 0.45 * sin(q.x * 0.113);
    float hamon = exp(-pow((q.y - hamonY) / 0.55, 2.0));
    steel += hamon * (warm * vec3(0.20, 0.11, 0.055) + cool * vec3(0.07, 0.08, 0.12));

    vec3 base = mix(PAGE, INK, 1.0 - smoothstep(size.y - 12.0, size.y, p.y));
    float contact = exp(-max(d, 0.0) * 0.22);
    vec3 drawing = base * (1.0 - 0.32 * contact) + vec3(0.008, 0.009, 0.022) * contact;
    drawing = mix(drawing, steel, mask);
    drawing += scaleRow(q, 0.0) + scaleRow(q, 1.0);

    // The strip is free except for window buttons; the header has only a free middle.
    float header = smoothstep(22.0, 25.0, p.y);
    float buttons = 1.0 - smoothstep(size.x - 160.0, size.x - 140.0, p.x);
    float middle = smoothstep(400.0, 430.0, p.x)
                 * (1.0 - smoothstep(size.x - 340.0, size.x - 320.0, p.x));
    float allowed = mix(buttons, middle, header);
    float bottom = 1.0 - smoothstep(size.y - 8.0, size.y, p.y);
    vec3 colour = mix(PAGE, mix(base, drawing, allowed), bottom);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
