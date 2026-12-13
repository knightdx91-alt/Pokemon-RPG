shader_type spatial;
// Sword / Shield materials with a second colour layer (Layer1Enable, LyCol0Tex), e.g. the iris under an eye: the base
// texture's alpha is a mask, 0 where the layer shows through. Both layers have their own UV scale / offset (the base's
// is set per frame by PokemonModel for eye / mouth atlas cells).
uniform sampler2D base_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D layer_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform vec2 uv_scale = vec2(1.0);
uniform float fill = 0.0;          // a share of the colour drawn regardless of light (the "Pokémon" app's field has no ambient)
uniform vec2 uv_offset = vec2(0.0);
uniform vec2 layer_scale = vec2(1.0);
uniform vec2 layer_offset = vec2(0.0);

void fragment() {
	vec4 b = texture(base_tex, UV * uv_scale + uv_offset);
	vec3 l = texture(layer_tex, UV * layer_scale + layer_offset).rgb;
	ALBEDO = mix(l, b.rgb, b.a);
	ROUGHNESS = 0.8;
	EMISSION = ALBEDO * fill;
}
