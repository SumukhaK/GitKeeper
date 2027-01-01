#version 440
// One slow breath of fire. It is let go, runs, curls and dies; then a pause, as between two breaths.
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

const float LOOP = 28.0;
const float WRAP = 64.0;     // the noise repeats after this many cells, so that the loop closes

float hash(vec2 p) {
    p.x = mod(p.x, WRAP);
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// Two breaths in a loop. How far the fire reaches, and how strong it is.
vec2 breath() {
    float a = mod(clock, LOOP * 0.5);
    float reach = smoothstep(0.4, 6.0, a);
    float force = smoothstep(0.2, 2.2, a) * smoothstep(12.6, 7.0, a);
    return vec2(reach, force);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    vec2 b = breath();
    float from = -14.0;
    float long_ = (size.x - 150.0) * (0.25 + 0.75 * b.x);
    float s = (p.x - from) / long_;

    // The hot air leaves fast and slows down: features stretch near the mouth and roll up further out.
    float run = clock * WRAP * 2.0 / LOOP / 2.0;
    float along = 6.4 * log(1.0 + max(p.x - from, 0.0) / 95.0);
    vec2 q = vec2(along * 1.5 - run, (p.y - 13.0) / 12.0);
    float w1 = noise(q * vec2(0.5, 1.0) + vec2(0.0, 3.7)) - 0.5;
    float w2 = noise(q * vec2(1.0, 1.4) + vec2(0.0, 9.1)) - 0.5;
    float wide = 3.0 + 9.5 * smoothstep(0.0, 0.5, s);
    float middle = 13.5 + (w1 * 15.0 + w2 * 5.0) * smoothstep(0.02, 0.7, s) - 3.0 * s;
    float off = (p.y - middle) / wide;

    float n = noise(vec2(q.x, off * 1.6 + w2 * 2.2 + 20.0)) * 0.62
            + noise(vec2(q.x * 2.0, off * 3.2 - w1 * 3.0 + 40.0)) * 0.38;
    float body = 1.0 - off * off;
    float fuel = b.y * smoothstep(1.02, 0.25, s) * smoothstep(-0.01, 0.03, s);
    float d = (body * 0.72 + n * 1.05 - 0.92) * smoothstep(0.0, 0.25, fuel) + (fuel - 1.0) * 0.62;
    float fire = smoothstep(0.0, 0.62, d);
    // Thin sheets inside the flame: where the noise crosses its middle.
    float sheet = exp(-pow((n - 0.52) / 0.055, 2.0)) * smoothstep(-0.12, 0.25, d);

    vec3 c = vec3(0.40, 0.055, 0.008) * smoothstep(-0.30, 0.45, d) * 0.55;
    c += SAFFRON * (fire * fire * 0.95 + sheet * 0.38);
    c += vec3(1.0, 0.68, 0.26) * pow(fire, 5.0) * 0.75;
    c += vec3(0.10, 0.12, 0.34) * sheet * smoothstep(0.55, 1.0, s) * 0.6;       // the cooling end turns violet

    // Sparks, carried by the same wind.
    for (int i = 0; i < 6; i++) {
        float k = float(i);
        float age = mod(clock - 2.2 - k * 1.15, LOOP * 0.5);
        float life = age / 6.5;
        if (life > 1.0) continue;
        vec2 at = vec2(from + 60.0 + (170.0 + 60.0 * k) * (1.0 - exp(-2.2 * life)),
                       13.0 + 7.0 * sin(k * 2.3 + life * 4.0) - 5.0 * life);
        float r = length((p - at) * vec2(0.75, 1.0));
        c += (vec3(1.0, 0.55, 0.18) * exp(-r * r * 1.7) + SAFFRON * 0.10 * exp(-r / 3.0))
            * smoothstep(0.0, 0.12, life) * smoothstep(1.0, 0.45, life);
    }

    vec3 night = vec3(0.010, 0.010, 0.011);
    vec3 ground = mix(night, page.rgb, smoothstep(24.0, size.y - 6.0, p.y));
    ground += vec3(0.16, 0.035, 0.006) * b.y * exp(-abs(p.y - 13.0) / 16.0) * smoothstep(1.1, 0.0, s) * 0.45;
    float free = smoothstep(400.0, 470.0, p.x) * smoothstep(size.x - 320.0, size.x - 380.0, p.x);
    float calm = mix(1.0, mix(0.10, 1.0, free), smoothstep(21.0, 30.0, p.y));
    calm *= smoothstep(size.x - 142.0, size.x - 200.0, p.x) * smoothstep(size.y - 8.0, 32.0, p.y);
    fragColor = vec4(ground + c * calm, 1.0) * qt_Opacity;
}
