#version 440
// A single kitsune exhalation: a curled flame, a hot heart, and three sparks.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float clock;
    vec2 size;
};

const float TAU = 6.2831853;
const float LOOP = 28.0;
const vec3 INK = vec3(0.0196);
const vec3 PAGE = vec3(0.0549, 0.0549, 0.0510);

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// Circular noise paths make the turbulence periodic without reversing at a cut.
vec3 flame(vec2 p) {
    float t = clock * TAU / LOOP;
    float breath = 0.5 - 0.5 * cos(t);
    float lengthPx = min(size.x * 0.34, 480.0) * (0.84 + 0.16 * breath);
    vec2 q = p - vec2(size.x * 0.32, 17.0);
    float s = q.x / lengthPx;
    float envelope = smoothstep(-0.025, 0.025, s) * (1.0 - smoothstep(0.86, 1.0, s));
    float centre = -5.0 * sin(s * 3.14159265)
                 + 3.2 * sin(s * 7.0 - t) * s
                 + 1.4 * sin(s * 15.0 + 2.0 * t) * s;
    vec2 np = vec2(s * 5.0, (q.y - centre) * 0.18);
    float n1 = noise(np + vec2(1.4 * cos(t), 1.4 * sin(t)));
    float n2 = noise(np * 2.1 + vec2(1.2 * cos(2.0 * t), 1.2 * sin(2.0 * t)));
    float width = (5.8 * pow(max(1.0 - s, 0.0), 0.75) + 0.35)
                * (0.90 + 0.18 * sin(t + s * 4.0)) * (0.78 + 0.38 * n1);
    float turbulence = ((n1 - 0.5) * 4.0 + (n2 - 0.5) * 2.0) * (0.3 + 0.7 * s);
    float y = q.y - centre + turbulence;
    float d = abs(y) / max(width, 0.25);
    float body = (1.0 - smoothstep(0.30, 1.12 + 0.30 * (n1 - 0.5), d)) * envelope;
    float glow = (1.0 - smoothstep(0.35, 2.2, d)) * envelope * 0.32;
    float filament = y + 1.2 * sin(s * 12.0 - t);
    float core = exp(-pow(filament / max(width * 0.24, 0.30), 2.0)) * envelope;
    core *= (0.50 + 0.50 * n2) * (1.0 - smoothstep(0.72, 0.97, s));
    return vec3(glow, body, core);
}

float spark(vec2 p, vec2 origin, float start, float life, vec2 velocity) {
    float age = mod(clock - start + LOOP, LOOP);
    if (age > life) return 0.0;
    float fade = smoothstep(0.0, 0.7, age) * (1.0 - smoothstep(life - 1.2, life, age));
    vec2 at = origin + velocity * age + vec2(0.0, 0.65) * age * age;
    float r = length(p - at);
    return fade * (exp(-r * r * 2.4) + 0.16 * exp(-r * 0.8));
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    vec3 f = flame(p);
    vec3 base = mix(PAGE, INK, 1.0 - smoothstep(size.y - 12.0, size.y, p.y));
    vec3 drawing = base;
    drawing += f.x * vec3(0.28, 0.055, 0.008);
    drawing += f.y * vec3(0.72, 0.22, 0.055);
    drawing += f.z * vec3(0.32, 0.38, 0.16);

    float sparks = spark(p, vec2(size.x * 0.43, 12.0), 4.0, 4.0, vec2(9.0, -4.0))
                 + spark(p, vec2(size.x * 0.52, 10.0), 13.0, 5.0, vec2(7.0, -3.0))
                 + spark(p, vec2(size.x * 0.39, 16.0), 22.0, 4.0, vec2(10.0, -4.5));
    drawing += sparks * vec3(0.95, 0.50, 0.16);

    // No bright fire behind header text or the window buttons.
    float header = smoothstep(22.0, 25.0, p.y);
    float buttons = 1.0 - smoothstep(size.x - 160.0, size.x - 140.0, p.x);
    float middle = smoothstep(400.0, 430.0, p.x)
                 * (1.0 - smoothstep(size.x - 340.0, size.x - 320.0, p.x));
    float allowed = mix(buttons, middle, header);
    float bottom = 1.0 - smoothstep(size.y - 8.0, size.y, p.y);
    vec3 colour = mix(PAGE, mix(base, drawing, allowed), bottom);
    fragColor = vec4(colour, 1.0) * qt_Opacity;
}
