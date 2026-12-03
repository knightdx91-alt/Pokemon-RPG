shader_type spatial;
render_mode cull_disabled;
// Kanto's caves (tools/lge_caves.py): Let's Go's cave shape drawn with Scarlet's terrain layers, projected from three
// sides in world space (Scarlet's own terrain does the same on steep ground): earth on floors, two stones on walls and
// ceilings, mixed by a slow noise. Let's Go's baked shading (vertex colour) darkens corners and crevices.
uniform sampler2D floor_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D wall_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D wall2_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float repeat_m = 5.0;
varying vec3 wp;
varying vec3 wn;
float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n2(vec2 p) { vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
vec3 tri(sampler2D t, vec3 p, vec3 b) {
	return texture(t, p.zy / repeat_m).rgb * b.x + texture(t, p.xz / repeat_m).rgb * b.y + texture(t, p.xy / repeat_m).rgb * b.z;
}
void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}
void fragment() {
	vec3 b = pow(abs(wn), vec3(4.0));
	b /= (b.x + b.y + b.z);
	float up = smoothstep(0.45, 0.75, wn.y);
	float m = smoothstep(0.35, 0.65, n2(wp.xz * 0.06 + wp.y * 0.03));
	vec3 wall = mix(tri(wall_tex, wp, b), tri(wall2_tex, wp, b), m);
	vec3 c = mix(wall, tri(floor_tex, wp, b), up);
	float shade = mix(1.0, COLOR.r, 0.75);
	ALBEDO = c * shade;
	ROUGHNESS = 0.95;
}
