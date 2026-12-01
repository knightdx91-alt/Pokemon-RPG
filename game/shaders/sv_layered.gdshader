shader_type spatial;
// Scarlet / Violet "Standard" material with two layers (houses' walls and roofs): the base colour tiles on UV 0,
// a second tiling layer (weathering / grime) shows where the per-surface mask (on UV 1) says so.
// col = mix(base(uv0), layer(uv0) * layer_color, mask(uv1).r * mask_scale)   (LayerBlendType Mix)
uniform sampler2D base_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D layer_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D mask_tex : filter_linear, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform bool has_normal = false;
uniform float mask_scale = 1.0;
uniform vec3 layer_color = vec3(1.0);
uniform vec4 uv = vec4(1.0, 1.0, 0.0, 0.0);
uniform vec4 layer_uv = vec4(1.0, 1.0, 0.0, 0.0);
uniform float roughness = 0.85;
void fragment() {
	vec2 u0 = UV * uv.xy + uv.zw;
	vec3 base = texture(base_tex, u0).rgb;
	vec3 lay = texture(layer_tex, UV * layer_uv.xy + layer_uv.zw).rgb * layer_color;
	float m = clamp(texture(mask_tex, UV2).r * mask_scale, 0.0, 1.0);
	ALBEDO = mix(base, lay, m);
	ROUGHNESS = roughness;
	if (has_normal) {
		NORMAL_MAP = texture(normal_tex, u0).rgb;
	}
}
