shader_type spatial;
render_mode cull_disabled;
// Trees, bushes and grass swaying (Scarlet's Tree / Grass shaders move them with a wind mask; here the sway grows with
// the height above the model's base). Works on MultiMesh instances: the phase comes from each instance's position.
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_tex = true;
uniform vec4 albedo : source_color = vec4(1.0);
uniform float alpha_cut = 0.0;
uniform float sway = 0.03;          // metres of sway per metre of height
uniform float speed = 1.4;
uniform bool use_instance_color = false;
// Leaves: lit with their normal leaned toward the sky (the usual foliage trick). On the owner's phone, leaf cards facing down or away
// from the sky came out solid black (2 Dec 2026; the software renderer here shows them fine), so no leaf may face away from the sky.
uniform bool foliage = false;
uniform float foliage_up = 0.6;
// Grass, as Scarlet's Grass shader draws it (each model's own settings, tools/sv_model.py -> extras "grass"):
// - lit with the ground's normal (EnableTerrainNormal), so a field shades like the ground under it;
// - each clump turned to face the camera (BillboardType), so leaves are never seen edge-on as thin spikes;
// - widened at random between scale_xz.x and scale_xz.y (GrassMin/MaxScaleXZ);
// - lightened by shade_color where gusts of wind pass, between shade_height.x and .y of the clump's height
//   (GrassWindShade*, shade type Add).
uniform bool ground_normal = false;
uniform bool billboard = false;
uniform vec2 scale_xz = vec2(1.0, 1.0);
uniform vec3 shade_color : source_color = vec3(0.0);
uniform float shade_power = 1.0;
uniform float shade_scale = 1.0;
uniform float shade_threshold = 1.0;
uniform vec2 shade_height = vec2(0.3, 0.7);
uniform float model_height = 0.45;
uniform float noise_scale = 1.0;
varying vec3 tint;
varying float hgt;
varying float gust_v;

float hash12(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), f.x), mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	vec3 o = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = max(VERTEX.y, 0.0);
	if (billboard) {
		vec3 cam = (inverse(MODEL_MATRIX) * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz;
		float a = atan(cam.x, cam.z);
		float ca = cos(a);
		float sa = sin(a);
		VERTEX.xz = vec2(VERTEX.x * ca + VERTEX.z * sa, -VERTEX.x * sa + VERTEX.z * ca);
	}
	VERTEX.xz *= mix(scale_xz.x, scale_xz.y, hash12(o.xz));
	float ph = TIME * speed + o.x * 0.21 + o.z * 0.17;
	float gust = 0.6 + 0.4 * sin(TIME * 0.37 + o.x * 0.03);
	vec2 d = vec2(sin(ph), sin(ph * 1.31 + 1.7) * 0.5) * sway * h * gust;
	VERTEX.xz += d;
	tint = use_instance_color ? COLOR.rgb : vec3(1.0);
	hgt = h / max(model_height, 0.01);
	// gusts: broad patches of wind rolling across the field
	gust_v = vnoise(o.xz * 0.08 * noise_scale + vec2(TIME * 0.35, TIME * 0.12));
	if (ground_normal) {
		NORMAL = normalize((inverse(MODEL_MATRIX) * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	}
}
void fragment() {
	vec4 c = has_tex ? texture(albedo_tex, UV) * albedo : albedo;
	if (alpha_cut > 0.0 && c.a < alpha_cut) {
		discard;
	}
	vec3 col = c.rgb * tint;
	float band = smoothstep(shade_height.x, shade_height.y, hgt);
	float g = smoothstep(0.3, 0.85, gust_v);            // where the wind is passing (matched to an in-game Poco Path shot)
	col += shade_color * pow(max(g, 1e-4), max(shade_power, 0.01)) * shade_scale * 0.045 * band;
	ALBEDO = clamp(col, vec3(0.0), vec3(4.0));   // never NaN / negative into the lighting
	if (foliage) {
		vec3 up = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
		vec3 n = NORMAL;                                   // Godot has already flipped it for back faces
		if (dot(n, n) < 1e-6) { n = up; }
		n = normalize(n);
		n -= up * (2.0 * min(dot(n, up), 0.0));           // a leaf facing down is lit as if facing up
		NORMAL = normalize(mix(n, up, foliage_up));
	}
	ROUGHNESS = 0.9;
	// no BACKLIGHT: on the Mobile renderer (the phone's) it turned every leaf and blade nearly black
}
