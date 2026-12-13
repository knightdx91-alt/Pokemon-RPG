shader_type spatial;
// Sword / Shield Pokémon surfaces (tools/swsh_models.py): the colour texture with the material's UV transform (eyes /
// mouths move it per frame), lit by the sun. Godot's StandardMaterial3D got no sunlight on the phone's Mobile renderer,
// so these models looked dull brown-grey in the open world (same finding as SvAssets' standard shader).
render_mode cull_disabled;
uniform sampler2D tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_tex = true;
uniform vec4 albedo : source_color = vec4(1.0);
uniform vec2 uv_scale = vec2(1.0);
uniform float fill = 0.0;          // a share of the colour drawn regardless of light (the "Pokémon" app's field has no ambient)
uniform vec2 uv_offset = vec2(0.0);
uniform float alpha_cut = 0.0;
uniform float roughness = 0.7;
void fragment() {
	vec4 c = has_tex ? texture(tex, UV * uv_scale + uv_offset) * albedo : albedo;
	if (alpha_cut > 0.0 && c.a < alpha_cut) { discard; }
	ALBEDO = c.rgb;
	ROUGHNESS = roughness;
	EMISSION = ALBEDO * fill;
}
