shader_type spatial;
// Ultra Moon materials whose first texture uses camera sphere / cube environment mapping (GFTextureMappingType
// CameraSphereEnvMap / CameraCubeEnvMap, e.g. Magnemite's metal): the texture is looked up from the view-space
// normal instead of the mesh UVs. Unlit, like the rest of the converted materials.
render_mode unshaded, cull_back;
uniform sampler2D tex : source_color, filter_linear_mipmap, repeat_enable;
uniform vec2 uv_scale = vec2(1.0);
uniform vec2 uv_offset = vec2(0.0);
void fragment() {
	vec2 uv = NORMAL.xy * vec2(0.5, -0.5) + 0.5;
	vec4 c = texture(tex, uv * uv_scale + uv_offset);
	ALBEDO = c.rgb;
}
