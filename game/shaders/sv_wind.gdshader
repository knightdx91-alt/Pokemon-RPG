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
// Grass: lit with the ground's normal (straight up), as Scarlet's grass shader does, so a field of blades shades like the
// ground under it instead of every blade catching the sun differently; darker toward the roots.
uniform bool ground_normal = false;
uniform float root_dark = 0.0;
varying vec3 tint;
varying float hgt;
void vertex() {
	vec3 o = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = max(VERTEX.y, 0.0);
	float ph = TIME * speed + o.x * 0.21 + o.z * 0.17;
	float gust = 0.6 + 0.4 * sin(TIME * 0.37 + o.x * 0.03);
	vec2 d = vec2(sin(ph), sin(ph * 1.31 + 1.7) * 0.5) * sway * h * gust;
	VERTEX.xz += d;
	tint = use_instance_color ? COLOR.rgb : vec3(1.0);
	hgt = h;
	if (ground_normal) {
		NORMAL = normalize((inverse(MODEL_MATRIX) * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	}
}
void fragment() {
	vec4 c = has_tex ? texture(albedo_tex, UV) * albedo : albedo;
	if (alpha_cut > 0.0 && c.a < alpha_cut) {
		discard;
	}
	ALBEDO = c.rgb * tint * mix(1.0 - root_dark, 1.0, smoothstep(0.0, 0.35, hgt));
	ROUGHNESS = 0.9;
	// no BACKLIGHT: on the Mobile renderer (the phone's) it turned every leaf and blade nearly black
}
