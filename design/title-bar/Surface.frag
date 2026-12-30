#version 440
// Technique 1: a black lacquer surface that moves like slow water. Not a design: see BRIEF.md.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;       // seconds
    vec2 size;         // the band in pixels
};

const float TAU = 6.2831853;
const float LOOP = 24.0;

// Rings that spread from where a drop fell, slower and weaker as they grow.
float ring(vec2 p, vec2 at, float age) {
    if (age < 0.0 || age > 7.0) return 0.0;
    float far = length((p - at) * vec2(1.0, 2.6));
    float front = 62.0 * age;
    float w = (far - front) / 26.0;
    return 5.0 * sin(w * 3.0) * exp(-w * w) * smoothstep(7.0, 1.0, age) * smoothstep(0.0, 0.4, age);
}

float height(vec2 p) {
    float t = clock * TAU / LOOP;
    // Waves that bend each other look like folds of silk, not like a sine curve.
    float bend = 34.0 * sin(p.x * 0.0061 + 2.0 * t) + 20.0 * sin(p.x * 0.0113 - t);
    float h = 15.0 * sin((p.y * 1.5 + bend) * 0.042 + p.x * 0.0042 - t);
    h += 6.0 * sin((p.y * 0.8 - bend) * 0.061 - p.x * 0.0095 + 2.0 * t);
    h += ring(p, vec2(size.x * 0.56, 24.0), mod(clock, LOOP) - 3.0);
    return h;
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    vec2 e = vec2(1.0, 0.0);
    vec2 slope = vec2(height(p + e.xy) - height(p - e.xy), height(p + e.yx) - height(p - e.yx)) * 0.5;
    vec3 n = normalize(vec3(-slope, 1.0));
    vec3 r = reflect(vec3(0.0, 0.0, -1.0), n);
    // Two long lights, seen in the folds: a warm one and a dim blue one behind it.
    float warm = smoothstep(0.80, 0.90, -r.y) * smoothstep(1.0, 0.93, -r.y);
    float cool = smoothstep(0.60, 0.95, r.y);
    float gloss = pow(clamp(dot(n, normalize(vec3(0.15, 0.62, 0.77))), 0.0, 1.0), 90.0);
    vec3 page = vec3(0.0549, 0.0549, 0.0510);
    vec3 light = warm * vec3(0.62, 0.22, 0.06) + cool * vec3(0.045, 0.055, 0.20) + gloss * vec3(1.0, 0.50, 0.24) * 0.42;
    // Bright on the stage, calm behind the header's words, gone at the page.
    float stage = smoothstep(52.0, 5.0, p.y);
    float free = smoothstep(size.x - 130.0, size.x - 260.0, p.x);
    vec3 colour = mix(page, vec3(0.022, 0.021, 0.024), stage) + light * stage * mix(0.18, 1.0, free);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
