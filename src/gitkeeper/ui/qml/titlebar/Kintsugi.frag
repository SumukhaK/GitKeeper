#version 440
// Kintsugi: a bowl of black lacquer, broken and mended with gold. The seams run through the whole bar,
// and warmth breathes through them like something still molten inside. After an idea by Kimi.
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
const float LOOP = 36.0;
const vec2 SHARD = vec2(104.0, 33.0);

vec2 hash2(vec2 c) {
    return fract(sin(vec2(dot(c, vec2(127.1, 311.7)), dot(c, vec2(269.5, 183.3)))) * 43758.5453);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash2(i).x, hash2(i + vec2(1, 0)).x, f.x),
               mix(hash2(i + vec2(0, 1)).x, hash2(i + vec2(1, 1)).x, f.x), f.y);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float t = clock * TAU / LOOP;

    // Clay doesn't break along a ruler.
    vec2 q = p + 9.0 * (vec2(noise(p * 0.045), noise(p * 0.045 + 31.0)) - 0.5)
               + 2.6 * (vec2(noise(p * 0.21 + 7.0), noise(p * 0.21 + 53.0)) - 0.5);

    // Which shard is this, and how far is the nearest seam, in pixels?
    vec2 u = q / SHARD + vec2(3.3, 5.62), cell = floor(u), f = fract(u), best = vec2(0.0), toward = vec2(0.0);
    float near = 9.0;
    for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
        vec2 g = vec2(i, j), r = g + 0.12 + 0.76 * hash2(cell + g) - f;
        if (dot(r, r) < near) { near = dot(r, r); best = g; toward = r; }
    }
    float d = 99.0;
    vec2 across = vec2(1.0, 0.0), other = vec2(0.0);
    for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {
        vec2 g = best + vec2(i, j), r = g + 0.12 + 0.76 * hash2(cell + g) - f, way = r - toward;
        if (dot(way, way) < 0.0001) continue;
        float away = dot(0.5 * (toward + r), way) / length(way / SHARD);
        if (away < d) { d = away; across = normalize(way / SHARD); other = g; }
    }
    vec2 mine = hash2(cell + best + 17.0), pair = hash2(2.0 * cell + best + other);

    // Warmth wanders through the seams: two slow waves that never meet in the same place twice in a round.
    float wave = 0.5 + 0.5 * sin(p.x * 0.0105 - 2.0 * t + 1.3 * sin(p.x * 0.0043 + t) + 0.05 * p.y);
    float breath = 0.5 + 0.5 * sin(p.x * 0.019 + 3.0 * t + 6.0 * pair.x);
    float heat = 0.20 + 0.80 * pow(wave, 2.2) * (0.62 + 0.38 * breath);

    // Every shard sits at its own angle, so each one catches the two lamps at its own moment.
    vec2 lean = mine - 0.5;
    float gloss = dot(lean, vec2(cos(t + 5.0 * mine.x), sin(t + 5.0 * mine.x))) + 0.012 * dot(toward * SHARD, vec2(0.35, 1.0));
    float sheen = exp(-pow((gloss - 0.22) / 0.10, 2.0));
    float cold = exp(-pow((gloss + 0.26) / 0.15, 2.0));
    vec3 glaze = vec3(0.007, 0.007, 0.009) + sheen * vec3(0.135, 0.108, 0.094) + cold * vec3(0.020, 0.024, 0.075);
    // The lacquer mirrors the gold beside it, and is chipped a little where it broke.
    glaze += heat * (0.20 * exp(-d / 3.2) + 0.075 * exp(-d / 11.0)) * vec3(1.0, 0.30, 0.055);
    float width = mix(0.75, 1.75, pair.y * pair.y) * (0.82 + 0.36 * noise(p * 0.12 + 90.0));
    glaze *= mix(0.25, 1.0, smoothstep(width, width + 1.6, d));

    // Poured gold: a rounded bead with a lit side and a dark side.
    float up = clamp(d / width, 0.0, 1.0);
    vec3 n = normalize(vec3(across * up * 1.25 + 0.5 * (vec2(noise(p * 0.5), noise(p * 0.5 + 9.0)) - 0.5), 1.0));
    float lit = max(dot(n, normalize(vec3(-0.45, -0.75, 0.62))), 0.0);
    vec3 gold = mix(vec3(0.23, 0.088, 0.022), vec3(1.0, 0.53, 0.17), heat) * (0.30 + 0.95 * lit);
    gold += pow(lit, 14.0) * mix(vec3(0.30, 0.16, 0.07), vec3(1.0, 0.84, 0.52), heat);
    vec3 colour = mix(gold, glaze, smoothstep(width - 0.5, width + 0.5, d));

    // Bright only in the strip. Quiet behind the words and the window's buttons, and gone into the page.
    float shade = smoothstep(size.x - 215.0, size.x - 140.0, p.x) * (1.0 - smoothstep(32.0, 40.0, p.y));
    colour *= mix(1.0, 0.30, smoothstep(24.0, 40.0, p.y)) * mix(1.0, 0.45, shade);
    colour = mix(colour, page.rgb, smoothstep(30.0, size.y - 5.0, p.y));
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), max(smoothstep(31.0, 37.0, p.y), shade));
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
