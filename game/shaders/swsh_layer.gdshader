shader_type spatial;
// Sword / Shield materials with a second colour layer (Layer1Enable, LyCol0Tex), e.g. the iris under an eye: the base
// texture's alpha is a mask, 0 where the layer shows through. Both layers have their own UV scale / offset (the base's
// is set per frame by PokemonModel for eye / mouth atlas cells).
uniform sampler2D base_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D layer_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform vec2 uv_scale = vec2(1.0);
uniform bool no_shadow = false;   // shadows don't land on it (the Pokémon you walk as, indoors: pk_out.gd)
uniform float fill = 0.0;          // a share of the colour drawn regardless of light (the "Pokémon" app's field has no ambient)
uniform vec2 uv_offset = vec2(0.0);
uniform vec2 layer_scale = vec2(1.0);
uniform vec2 layer_offset = vec2(0.0);

void fragment() {
	vec4 b = texture(base_tex, UV * uv_scale + uv_offset);
	vec3 l = texture(layer_tex, UV * layer_scale + layer_offset).rgb;
	ALBEDO = mix(l, b.rgb, b.a);
	ROUGHNESS = 0.8;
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
