#version 440
// How one style becomes the next. The story goes round: a fire forges the katana, the steel cools and glows,
// rain falls on it and leaves drops of water, and a new fire dries them.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float progress;    // 0: only the old style, 1: only the new one
    float kind;        // 0: a plain melt, 1: the forge, 2: the rain, 3: the fire that dries
    float seconds;     // how long the change takes
    vec2 size;         // the band in pixels
};
layout(binding = 1) uniform sampler2D before;
layout(binding = 2) uniform sampler2D after;

const vec3 SAFFRON = vec3(1.0, 0.36, 0.09);

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// Glowing metal: from dark red over saffron to nearly white.
vec3 glowing(float h) {
    return vec3(0.26, 0.055, 0.010) * smoothstep(0.02, 0.40, h) + SAFFRON * smoothstep(0.18, 0.95, h) * 0.80
        + vec3(0.5, 0.42, 0.26) * smoothstep(0.75, 1.30, h);
}

// Sparks that fly up from the place where the fire works, and fall.
vec3 sparks(vec2 p, float now, float front, float speed) {
    vec3 c = vec3(0.0);
    for (int i = 0; i < 14; i++) {
        float k = float(i);
        float life = 0.7 + 0.7 * hash(vec2(k, 3.0));
        float turn = floor(now / life + hash(vec2(k, 5.0)));
        float age = fract(now / life + hash(vec2(k, 5.0))) * life;
        float r = hash(vec2(k, turn));
        vec2 at = vec2(front - speed * age - 6.0 + (r - 0.25) * 150.0 * age, 20.0 - (26.0 + 26.0 * hash(vec2(turn, k))) * age + 42.0 * age * age);
        vec2 q = (p - at) * vec2(0.8, 1.0);
        c += (vec3(1.0, 0.70, 0.32) * exp(-dot(q, q) * 1.3) + SAFFRON * 0.12 * exp(-length(q) / 2.5)) * (1.0 - age / life);
    }
    return c;
}

// The fire runs along the bar. Behind it lies the blade, white hot, and cools from the start to the end.
vec3 forge(vec2 p, vec3 a, vec3 b) {
    float now = progress * seconds;
    float work = seconds * 0.62;                               // so long the fire runs; then the last steel cools
    float speed = (size.x + 160.0) / work;
    float front = -60.0 + speed * now;
    float ragged = 26.0 * (noise(vec2(p.y * 0.16 - now * 2.0, now * 1.6)) - 0.5) + 14.0 * (noise(vec2(p.y * 0.4, now * 4.0)) - 0.5);
    float behind = front + ragged - p.x;
    float since = max(behind, 0.0) / speed;                    // seconds since the fire was here
    float hot = exp(-since / (seconds * 0.20)) * mix(1.0, 0.30, smoothstep(size.x - 230.0, size.x - 140.0, p.x));
    float shape = dot(b, vec3(0.5, 0.35, 0.15));               // what the steel shows of itself
    float flicker = 0.90 + 0.10 * noise(vec2(p.x * 0.05 - now * 3.0, now * 5.0));
    float strip = smoothstep(33.0, 30.5, p.y) * smoothstep(0.0, 5.0, p.y + 30.0 * shape);
    vec3 metal = glowing((0.24 + 1.9 * pow(shape, 0.60)) * hot * flicker) * mix(0.0, 1.0, strip);
    vec3 warm = b * mix(vec3(1.0), vec3(1.15, 0.62, 0.36), smoothstep(0.02, 0.30, hot));
    vec3 steel = mix(warm, max(metal, warm * 0.4), smoothstep(0.08, 0.50, hot));
    vec3 c = mix(a, steel, smoothstep(-6.0, 34.0, behind));
    // The fire itself, thickest where it works.
    float bend = 2.2 * (noise(vec2((p.x - front) * 0.03 + now * 1.5, p.y * 0.10)) - 0.5);
    float tongue = noise(vec2((p.x - front) * 0.040 + now * 2.4 + bend, p.y * 0.12 - now * 1.2)) * 0.62
                 + noise(vec2((p.x - front) * 0.085 + now * 3.6 - bend, p.y * 0.25 - now * 2.1)) * 0.38;
    float near = exp(-pow((p.x - front + 8.0) / (p.x < front - 8.0 ? 120.0 : 52.0), 2.0)) * exp(-pow((p.y - 15.0) / 13.0, 2.0));
    float fire = smoothstep(0.12, 0.95, near * (0.05 + 1.60 * tongue * tongue + 0.35 * tongue));
    c *= 1.0 - 0.55 * fire;
    c += vec3(0.30, 0.060, 0.010) * near * 0.45 * strip;
    c += SAFFRON * pow(fire, 1.4) * 0.85 * (0.62 + 0.55 * tongue) + vec3(0.9, 0.62, 0.28) * smoothstep(0.62, 1.0, fire * (0.55 + 0.75 * noise(vec2((p.x - front) * 0.07 + now * 5.0 + 2.0 * bend, p.y * 0.30 + bend)))) * 0.75;
    return c + sparks(p, now, front, speed) * smoothstep(1.0, 0.85, now / work);
}

// One layer of rain: thin slanting threads of light.
float threads(vec2 p, float now, float wide, float speed, float layer) {
    p.x += p.y * 0.16;
    float lane = floor(p.x / wide);
    float r = hash(vec2(lane, layer));
    float y = p.y / 74.0 + r * 7.0 - now * speed * (0.85 + 0.3 * r);
    float turn = floor(y), f = fract(y);
    float x = (hash(vec2(lane, turn + layer * 17.0)) * 0.8 + 0.1) * wide;
    float thread = exp(-pow((p.x - lane * wide - x) / 0.55, 2.0));
    return thread * smoothstep(0.62, 0.97, f) * smoothstep(1.0, 0.985, f) * step(0.45, hash(vec2(turn, lane + layer)));
}

// Rain sets in, falls on the hot scales, and where each drop lands the water takes over.
vec3 rain(vec2 p, vec3 a, vec3 b) {
    float now = progress * seconds;
    float fall = smoothstep(0.0, 0.16, progress) * smoothstep(1.0, 0.80, progress);
    float wet = 0.0, rings = 0.0;
    for (int row = 0; row < 2; row++) for (int side = -1; side <= 1; side++) {
        float wide = row == 0 ? 46.0 : 31.0;
        float cell = floor(p.x / wide) + float(side);
        float r = hash(vec2(cell, float(row) + 9.0));
        float at = 0.16 + 0.50 * hash(vec2(cell, float(row) + 4.0));       // when it lands here
        float age = (progress - at) * seconds;
        if (age < 0.0) continue;
        vec2 middle = vec2((cell + 0.2 + 0.6 * r) * wide, 6.0 + 16.0 * hash(vec2(cell, float(row) + 2.0)));
        float d = length((p - middle) * vec2(0.62, 1.0));
        float reach = 34.0 * (1.0 - exp(-age * 0.95));
        wet = max(wet, smoothstep(reach + 1.0, reach - 7.0, d));
        float splash = length((p - middle) * vec2(0.50, 1.35));
        rings += exp(-pow((splash - 9.0 * (1.0 - exp(-age * 5.0))) / 0.8, 2.0)) * exp(-age * 5.5) * smoothstep(34.0, 26.0, p.y);
    }
    wet = max(wet, smoothstep(0.80, 1.0, progress));
    // The embers go out under the rain, and steam rises where they were.
    float ember = clamp(a.r - a.b * 1.4, 0.0, 1.0);
    vec3 dim = mix(a, a * vec3(0.42, 0.50, 0.62), smoothstep(0.05, 0.55, progress));
    float steam = noise(vec2(p.x * 0.018 - now * 0.25, p.y * 0.07 + now * 0.9)) * noise(vec2(p.x * 0.045 + now * 0.3, p.y * 0.11 + now * 1.4));
    vec3 c = mix(dim, b, wet);
    c += vec3(0.30, 0.31, 0.36) * steam * smoothstep(0.08, 0.35, progress) * smoothstep(0.85, 0.5, progress) * smoothstep(40.0, 14.0, p.y) * (0.5 + ember);
    c += vec3(0.75, 0.74, 0.80) * rings * 0.55 * (1.0 - smoothstep(0.85, 1.0, progress));
    float drops = threads(p, now, 13.0, 1.9, 1.0) * 0.55 + threads(p, now, 8.0, 1.5, 2.0) * 0.30 + threads(p + 5.0, now, 21.0, 2.4, 3.0) * 0.85;
    return c + vec3(0.66, 0.68, 0.80) * drops * fall * mix(0.16, 0.80, smoothstep(36.0, 24.0, p.y));
}

// A new breath of fire comes in from the left, and the water dries before it.
vec3 dry(vec2 p, vec3 a, vec3 b) {
    float now = progress * seconds;
    float front = mix(-120.0, size.x + 120.0, progress);
    float gone = smoothstep(-90.0, 60.0, front - p.x + 50.0 * (noise(vec2(p.x * 0.02, p.y * 0.08 - now)) - 0.5));
    float steam = noise(vec2(p.x * 0.02 - now * 0.5, p.y * 0.07 + now * 1.1)) * exp(-pow((p.x - front) / 90.0, 2.0));
    vec3 c = mix(a, b, gone);
    c += (vec3(0.16, 0.15, 0.17) * steam + SAFFRON * 0.16 * exp(-pow((p.x - front + 40.0) / 70.0, 2.0))) * smoothstep(40.0, 16.0, p.y);
    return c;
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    vec3 a = texture(before, qt_TexCoord0).rgb, b = texture(after, qt_TexCoord0).rgb;
    vec3 c = kind < 0.5 ? mix(a, b, smoothstep(0.0, 1.0, progress))
        : kind < 1.5 ? forge(p, a, b) : kind < 2.5 ? rain(p, a, b) : dry(p, a, b);
    c = mix(a, c, smoothstep(0.0, 0.03, progress));
    c = mix(c, b, smoothstep(0.96, 1.0, progress));
    // Behind the words and the buttons nothing may be brighter than this.
    float peak = max(c.r, max(c.g, c.b));
    float shade = smoothstep(size.x - 215.0, size.x - 138.0, p.x);
    c *= mix(1.0, min(1.0, 0.20 / max(peak, 0.001)), max(smoothstep(31.0, 37.0, p.y), shade));
    fragColor = vec4(c, 1.0) * qt_Opacity;
}
