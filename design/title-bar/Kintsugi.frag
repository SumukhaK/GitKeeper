#version 440
// Black glazed ceramic, cut by four repairs. The metal is poured above the glaze; both share one curved surface.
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
const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);

float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }

// Each fracture crosses both edges of the band. Its width and crooked path belong to that seam alone.
float seam(vec2 p, float id) {
    float seed = hash(id + 2.7);
    float lean = mix(-0.48, 0.48, hash(id + 8.1));
    float x = size.x * (0.12 + 0.25 * id) + lean * (p.y - 12.0);
    x += 3.4 * sin(p.y * 0.16 + seed * TAU) + 1.5 * sin(p.y * 0.39 + seed * 19.0);
    float width = 1.10 + 0.30 * seed + 0.12 * sin(p.y * 0.28 + id);
    return abs(p.x - x) / sqrt(1.0 + lean * lean) / width;
}

float nearest(vec2 p, out float id) {
    float d = 10000.0;
    id = 0.0;
    for (int i = 0; i < 4; i++) {
        float di = seam(p, float(i));
        if (di < d) { d = di; id = float(i); }
    }
    return d;
}

// A broad ceramic bow and rounded, raised repairs. Four samples give the glaze and metal their normals.
float height(vec2 p) {
    float id;
    float d = nearest(p, id);
    float bowl = 3.2 * sin(p.x * 0.009 + p.y * 0.035);
    bowl += 1.4 * sin(p.x * 0.021 - p.y * 0.060 + 0.8);
    return bowl + 3.0 * exp(-d * d * 0.85);
}

float heat(float id) {
    float t = clock * TAU / LOOP;
    float seed = hash(id + 17.0);
    float slow = 0.5 + 0.5 * sin(t + seed * TAU);
    float afterglow = 0.5 + 0.5 * sin(3.0 * t + seed * 11.0);
    return 0.16 + 0.58 * slow * slow + 0.18 * afterglow;
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float t = clock * TAU / LOOP;
    float turn = 0.44 * sin(t) + 0.16 * sin(2.0 * t + 0.5);
    float id;
    float d = nearest(p, id);

    vec2 e = vec2(0.75, 0.0);
    vec2 slope = vec2(height(p + e.xy) - height(p - e.xy),
                      height(p + e.yx) - height(p - e.yx)) / 1.5;
    vec3 n = normalize(vec3(-slope, 1.0));
    vec3 r = reflect(vec3(0.0, 0.0, -1.0), n);

    // One long soft window bends over every repair; a dim indigo lamp catches the opposite glaze.
    vec2 w = (r.xy - vec2(turn * 0.34, -0.17)) * vec2(1.35, 3.8);
    float window = exp(-2.0 * dot(w, w));
    float cool = pow(max(dot(n, normalize(vec3(0.46, -0.24, 0.86))), 0.0), 22.0);
    vec3 glaze = window * vec3(0.40, 0.32, 0.26) * 0.58;
    glaze += cool * vec3(0.035, 0.045, 0.15);
    glaze += vec3(0.009, 0.008, 0.012);

    // The seam is not a painted line: its rounded height catches a separate hard lamp.
    float h = heat(id);
    float spec = pow(max(dot(n, normalize(vec3(-0.24 + turn * 0.16, -0.40, 0.88))), 0.0), 38.0);
    vec3 metal = vec3(0.095, 0.031, 0.008) + SAFFRON * (0.10 + 0.48 * h * h);
    metal += vec3(1.0, 0.72, 0.34) * spec * (0.35 + 0.65 * h);
    metal += SAFFRON * 0.10 * exp(-d * d * 1.8) * h;
    float metalMask = 1.0 - smoothstep(0.72, 1.25, d);
    vec3 light = mix(glaze, metal, metalMask);

    float stage = 1.0 - smoothstep(24.0, 67.0, p.y);
    vec3 night = mix(vec3(0.012, 0.012, 0.013), page.rgb, smoothstep(24.0, 67.0, p.y));
    vec3 colour = night + light * stage;
    float buttons = smoothstep(size.x - 175.0, size.x - 138.0, p.x) * (1.0 - smoothstep(30.0, 38.0, p.y));
    float shade = max(smoothstep(32.0, 37.0, p.y), buttons);
    float peak = max(colour.r, max(colour.g, colour.b));
    colour *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), shade);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
