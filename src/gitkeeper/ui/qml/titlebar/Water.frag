#version 440
// Clear drops of water along the whole bar, on folds of black lacquer. They grow, drift, run into each other
// and become one, and each bends the light that lies behind it.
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
const float LOOP = 24.0;

float height(vec2 p) {
    float t = clock * TAU / LOOP;
    // Waves that bend each other look like folds of silk, not like a sine curve.
    float bend = 34.0 * sin(p.x * 0.0061 + 2.0 * t) + 20.0 * sin(p.x * 0.0113 - t);
    float h = 15.0 * sin((p.y * 1.5 + bend) * 0.042 + p.x * 0.0042 - t);
    h += 6.0 * sin((p.y * 0.8 - bend) * 0.061 - p.x * 0.0095 + 2.0 * t);
    return h;
}

// The lacquer as a function, so that a drop can look at another part of it.
vec3 lacquer(vec2 p) {
    vec2 e = vec2(1.0, 0.0);
    vec2 slope = vec2(height(p + e.xy) - height(p - e.xy), height(p + e.yx) - height(p - e.yx)) * 0.5;
    vec3 n = normalize(vec3(-slope, 1.0));
    vec3 r = reflect(vec3(0.0, 0.0, -1.0), n);
    // Two long lights, seen in the folds: a warm one and a dim blue one behind it.
    float warm = smoothstep(0.80, 0.90, -r.y) * smoothstep(1.0, 0.93, -r.y);
    float cool = smoothstep(0.60, 0.95, r.y);
    float gloss = pow(clamp(dot(n, normalize(vec3(0.15, 0.62, 0.77))), 0.0, 1.0), 90.0);
    vec3 light = warm * vec3(0.62, 0.22, 0.06) + cool * vec3(0.045, 0.055, 0.20) + gloss * vec3(1.0, 0.50, 0.24) * 0.42;
    // Bright on the stage, calm behind the header's words, gone at the page.
    float stage = smoothstep(52.0, 5.0, p.y);
    float free = smoothstep(size.x - 130.0, size.x - 260.0, p.x);
    vec3 colour = mix(page.rgb, vec3(0.022, 0.021, 0.024), stage) + light * stage * mix(0.18, 1.0, free);
    return colour;
}

// Joins two shapes with a soft neck, as surface tension does.
float join(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * h * k / 6.0;
}

float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }

// One place along the bar, one drop. It swells and shrinks with its own rhythm, and now and then it runs
// towards its neighbour.
float drop(vec2 p, float place) {
    float t = clock * TAU / LOOP;
    float a = hash(place), b = hash(place + 31.0), c = hash(place + 57.0);
    float pull = smoothstep(0.25, 0.95, sin(t + a * TAU));
    float side = mod(place, 2.0) < 0.5 ? 1.0 : -1.0;
    vec2 at = vec2((place + 0.5 + 0.34 * (b - 0.5)) * 74.0, 9.0 + 10.0 * c);
    at += vec2(side * 25.0 * pull + 3.0 * sin(2.0 * t + b * TAU), (15.0 - at.y) * 0.6 * pull);
    float big = mix(4.0, 11.5, a * a) * (0.86 + 0.14 * sin(2.0 * t + c * TAU));
    float calm = smoothstep(size.x - 120.0, size.x - 200.0, at.x);         // none behind the window buttons
    float wobble = 0.07 * sin(clock * TAU * 14.0 / LOOP + a * TAU) * pull;
    return length((p - at) * vec2(0.88 - wobble, 1.0 + wobble)) - mix(-30.0, big, calm);
}

float drops(vec2 p) {
    float place = floor(p.x / 74.0);
    return join(join(drop(p, place - 1.0), drop(p, place), 11.0), drop(p, place + 1.0), 11.0);
}

float dome(vec2 p) {
    float e = clamp(-drops(p) / 11.0, 0.0, 1.0);
    return 9.0 * sqrt(1.0 - (1.0 - e) * (1.0 - e));
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float d = drops(p);
    vec2 e = vec2(0.7, 0.0);
    vec2 slope = vec2(dome(p + e.xy) - dome(p - e.xy), dome(p + e.yx) - dome(p - e.yx)) / 1.4;
    vec3 n = normalize(vec3(-slope, 1.0));
    // Behind the drop everything is upside down and bigger; red and blue bend a little differently.
    vec2 bend = n.xy * 46.0;
    vec3 inside = vec3(lacquer(p - bend * 0.94).r, lacquer(p - bend).g, lacquer(p - bend * 1.06).b) * 1.25;
    float rim = pow(1.0 - n.z, 2.2);
    inside *= 1.0 - 0.55 * rim;                                                  // a dark edge gives it a body
    inside += vec3(1.0, 0.86, 0.70) * rim * smoothstep(0.35, 0.95, n.y) * 0.55;  // light gathers at the bottom
    inside += vec3(1.0, 0.97, 0.92) * smoothstep(0.955, 0.985, dot(n, normalize(vec3(-0.42, -0.55, 0.72)))) * 0.9;
    float shadow = exp(-max(drops(p - vec2(0.0, 4.0)), 0.0) / 5.0);
    vec3 colour = mix(inside, lacquer(p) * (1.0 - 0.6 * shadow), smoothstep(-0.7, 0.7, d));
    // Behind the words and the buttons nothing may be brighter than this.
    float shade = smoothstep(size.x - 175.0, size.x - 138.0, p.x);
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), max(smoothstep(31.0, 37.0, p.y), shade));
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
