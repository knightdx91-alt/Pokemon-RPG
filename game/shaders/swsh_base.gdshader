shader_type spatial;
// Sword / Shield Pokémon surfaces (tools/swsh_models.py): the colour texture with the material's UV transform (eyes /
// mouths move it per frame), lit by the sun. Godot's StandardMaterial3D got no sunlight on the phone's Mobile renderer,
// so these models looked dull brown-grey in the open world (same finding as SvAssets' standard shader).
render_mode cull_disabled;
uniform sampler2D tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_tex = true;
uniform vec4 albedo : source_color = vec4(1.0);
uniform vec2 uv_scale = vec2(1.0);
uniform bool no_shadow = false;   // shadows don't land on it (the Pokémon you walk as, indoors: pk_out.gd)
uniform float fill = 0.0;          // a share of the colour drawn regardless of light (the "Pokémon" app's field has no ambient)
uniform vec2 uv_offset = vec2(0.0);
uniform float alpha_cut = 0.0;
uniform float roughness = 0.7;
void fragment() {
	vec4 c = has_tex ? texture(tex, UV * uv_scale + uv_offset) * albedo : albedo;
	if (alpha_cut > 0.0 && c.a < alpha_cut) { discard; }
	ALBEDO = c.rgb;
	ROUGHNESS = roughness;
}
void light() {
	float ndl = dot(NORMAL, LIGHT);
	float att = (no_shadow && LIGHT_IS_DIRECTIONAL) ? 1.0 : ATTENUATION;
	if (fill > 0.0) {
		float t = smoothstep(-0.45, 0.15, ndl);
		float lit = t * att;
		vec3 sh = vec3(0.64, 0.62, 0.68);
		DIFFUSE_LIGHT += mix(sh, vec3(1.0), lit) * LIGHT_COLOR / PI;
	} else {
		DIFFUSE_LIGHT += max(ndl, 0.0) * att * LIGHT_COLOR / PI;
	}
}
