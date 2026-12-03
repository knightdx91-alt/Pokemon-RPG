shader_type spatial;
// Gas / smoke shells on Sword-Shield Pokémon (Gastly's SmokeMask / SmokeCore ...): Game Freak draws them with a smoke
// effect shader that isn't in the model files; the converted surfaces have no texture and came out as a solid white or
// orange ball. Drawn here as soft see-through gas, thickest where the shell faces you and fading to nothing at its rim.
render_mode unshaded, cull_back, depth_draw_never, blend_mix;
uniform vec4 gas : source_color = vec4(0.22, 0.12, 0.32, 1.0);
uniform float density = 0.55;
uniform float rim = 2.2;
void fragment() {
	float f = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	ALBEDO = gas.rgb;
	ALPHA = density * pow(f, rim);
}
