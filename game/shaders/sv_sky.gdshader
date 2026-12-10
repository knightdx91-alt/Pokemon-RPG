shader_type sky;
// Paldea's daytime sky for the Scarlet test: deep blue overhead fading to a pale haze at the horizon, soft white
// clouds, the sun. Below the horizon (past the sea plane) it turns the far sea's colour, so there's no band.
// No TIME: a still sky lets Godot render it (and the sky light it gives) once instead of every frame.
uniform vec3 zenith : source_color = vec3(0.12, 0.33, 0.76);
uniform vec3 horizon : source_color = vec3(0.52, 0.71, 0.93);
uniform vec3 sea : source_color = vec3(0.36, 0.60, 0.80);
uniform float cloud_cover = 0.42;
uniform float cloud_light = 1.0;      // 1 by day; lower at dusk and night (scripts/day_clock.gd)

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	for (int k = 0; k < 5; k++) {
		v += a * noise(p);
		p = p * 2.03 + vec2(1.7, 9.2);
		a *= 0.5;
	}
	return v;
}
void sky() {
	vec3 d = EYEDIR;
	if (d.y < 0.0) {
		COLOR = mix(horizon, sea, clamp(-d.y * 6.0, 0.0, 1.0));
	} else {
		vec3 c = mix(horizon, zenith, pow(d.y, 0.32));
		vec2 uv = d.xz / (d.y + 0.15) * 1.4;
		float n = fbm(uv);
		float cl = smoothstep(1.0 - cloud_cover, 1.18 - cloud_cover, n) * smoothstep(0.02, 0.2, d.y);
		vec3 cc = mix(vec3(0.80, 0.84, 0.90), vec3(1.0), smoothstep(0.55, 0.85, n));
		c = mix(c, cc * cloud_light, cl * 0.92);
		if (LIGHT0_ENABLED) {
			float sd = max(dot(d, LIGHT0_DIRECTION), 0.0);
			c += LIGHT0_COLOR * (pow(sd, 900.0) * 6.0 + pow(sd, 10.0) * 0.12) * (1.0 - cl);
		}
		COLOR = c;
	}
}
