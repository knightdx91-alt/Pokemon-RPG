shader_type spatial;
// Legends Z-A "BuildingTilingColorAdjust" (walls, floors, ceilings of its buildings and rooms): a tiling colour texture on
// UV 0 times the surface's baked grey light / AO map on UV 1 (tools/sv_model.py exports both).
uniform sampler2D base_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D gray_tex : source_color, filter_linear, repeat_disable;
uniform bool has_gray = false;
uniform float gray_strength = 1.0;
uniform float tiling = 1.0;
uniform float roughness = 0.8;
void fragment() {
	vec3 c = texture(base_tex, UV * tiling).rgb;
	if (has_gray) {
		vec3 g = vec3(texture(gray_tex, UV2).r);    // the map packs other data in G and B
		c *= mix(vec3(1.0), g, clamp(gray_strength, 0.0, 1.0));
	}
	ALBEDO = c;
	ROUGHNESS = roughness;
}
