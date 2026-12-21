// Let's Go Pikachu / Eevee's field look for the "Pokémon" app (scripts/pk_material.gd fills it from each material's own
// samplers, floats and colours, tools/lge_field.py). Let's Go's shaders themselves (BNSH, Maxwell code) aren't decoded:
// how the inputs combine is read from the data and fitted to the game's look.
//  - Lighting: one sun (bin/field/draw_env/default/EnvDirLight1); the lit fraction comes from the material's
//    ShadowToonTable (a 1D ramp over N.L), times the shadow map, then lerps from Shadow_Color (Let's Go's teal shade,
//    0.235 0.361 0.391 on almost every material) to full light. lightToonTable (lights only the top of N.L) adds
//    lightColor or blends toward the material's highlight texture (Texture02 / HighlightMap). Rim light: RimColor,
//    RimLight_Min / Max / Strength over 1 - N.V. LightProjMap (cloud01) = slow cloud shadows over the lit side.
//  - Vertex colour 1 multiplies the albedo (baked shade: its darkest values lean to the shadow colour).
//  - mode: 0 object / default, 1 ground (grass + soil, border mask), 2 cliff / rock, 3 tree canopy, 4 lawn edge,
//    5 grass blades, 6 grass strip, 7 window, 8 sea, 9 wave, 10 character, 11 encounter grass (FieldEncGrassShader01:
//    its toon table is all white, so tall grass is never shaded; LightColor x Texture02 lights the blade tips).
//  Grass / leaf cards are drawn two-sided with an upward normal (pk_material.gd makes that copy of this shader).
shader_type spatial;
render_mode depth_draw_opaque, cull_back, diffuse_lambert, specular_disabled;

uniform int mode = 0;
uniform sampler2D t0 : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D t1 : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D t2 : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D t3 : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D m0 : hint_default_white, filter_linear_mipmap, repeat_enable;   // border / alpha masks (alpha)
uniform sampler2D m1 : hint_default_white, filter_linear_mipmap, repeat_enable;   // green_blend (red)
uniform sampler2D toon : hint_default_white, filter_linear, repeat_disable;
uniform sampler2D light_toon : hint_default_black, filter_linear, repeat_disable;
uniform sampler2D cloud : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform bool has_t1 = false;
uniform bool has_t2 = false;
uniform bool has_light_toon = false;
uniform bool chara_lt = false;   // mode 10: `toon` holds a Let's Go partner's light table as a lit weight across N.L
uniform bool use_vcol = true;
uniform bool tree_colour = false;   // FieldTreeShader02: colour in Texture01
uniform bool up_normal = false;
uniform bool shore = false;   // mode 8, Johto's shore water: UV set 1 x = shallowness (1 at the waterline), tinted toward sand + foam (OURS)
uniform float glow_gain = 0.0;
uniform vec3 alpha_light = vec3(1.0);   // FieldGroundShader01's Alpha_light (green): tints its grass (amount fitted by eye)     // > 0: an added light cone (bm_comlight), its picture x this   // grass cards: lit as the ground under them
uniform int m0_uv = 1;            // which UV set the mask reads (0, 1, 2)
uniform float alpha_cut = 0.0;
uniform bool blend_invert = false;  // mode 1: the BlendTex is opaque with clear detail (see PkMaterial._edge_opaque)    // > 0: cut-out
uniform bool deco = false;
uniform bool deco_set2 = false;   // mode 4 deco: the shape is on UV set 2, V flipped (cave pebble decals)        // mode 4: the map is Let's Go's grassdecoration atlas (alpha = the card's shape)
uniform vec3 shadow_color = vec3(0.235, 0.361, 0.391);   // linear, as the material stores it
uniform vec3 light_color = vec3(0.0);
uniform vec3 rim_color = vec3(0.0);
uniform vec3 rim_color2 = vec3(0.0);
uniform vec3 color_a = vec3(1.0);
uniform vec3 color_b = vec3(1.0);
uniform vec4 rim = vec4(1.0, 1.0, 0.0, 0.0);   // min, max, strength
uniform vec4 uv_a = vec4(1.0, 1.0, 0.0, 0.0);  // Tex01 scale / translate
uniform vec4 uv_b = vec4(1.0, 1.0, 0.0, 0.0);  // Tex02 scale / translate
uniform vec4 scroll = vec4(0.0);               // water: tex01 / tex02 speeds
uniform float cloud_scale = 0.5;
uniform float cloud_amount = 0.35;
uniform float time_of_day = 1.0;               // 1 day, lerps the light toward the evening tint below
uniform vec3 evening = vec3(1.0, 0.62, 0.4);
// trees between the camera and the player thin out (screen dither) so you stay in view; set every frame by pk_field.gd.
// OURS: Let's Go's own occlusion handling isn't decoded.
uniform vec3 see_from = vec3(0.0);
uniform vec3 see_to = vec3(0.0);
uniform float see_r = 0.0;
uniform bool see_full = false;   // a story scene: trees between the lens and the cast vanish, not dither (cast stays solid)   // ours: Let's Go has no evening (no clock); asked for as a check

varying vec3 v_world;
varying vec2 v_uv3;    // Let's Go's third UV set (glTF TEXCOORD_2 -> CUSTOM0)
varying vec3 v_hi;       // highlight albedo (lit-top colour) - base albedo
varying float v_lit_mul;
varying vec3 v_sdw;      // mode 10 with has_t2: the shadow texture / the lit one (Let's Go's ColSdw0Tex)

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_uv3 = CUSTOM0.xy;
}

vec2 uvset(int k, vec2 a, vec2 b, vec2 c) {
	return k == 0 ? a : (k == 1 ? b : c);
}

void fragment() {
	vec2 u0 = UV;
	vec2 u1 = UV2;
	vec2 u2 = v_uv3;
	vec3 col = vec3(1.0);
	float alpha = 1.0;
	v_hi = vec3(0.0);
	v_lit_mul = 1.0;
	v_sdw = vec3(1.0);
	vec4 vc = use_vcol ? COLOR : vec4(1.0);
	if (mode == 0 || mode == 10) {
		vec4 a = texture(t0, u0 * uv_a.xy + uv_a.zw);
		col = a.rgb;
		alpha = a.a;
		if (has_t1) {
			v_hi = texture(t1, u0 * uv_b.xy + uv_b.zw).rgb - col;
		}
		if (mode == 10 && has_t2) {
			v_sdw = texture(t2, u0 * uv_a.xy + uv_a.zw).rgb / max(col, vec3(0.03));
		}
	} else if (mode == 1) {
		float g = texture(m1, u1).r;                       // GrassBlendTex on UV set 2: large soft patches
		vec3 grass = mix(texture(t0, u0).rgb, texture(t1, u0).rgb, g) * mix(vec3(1.0), alpha_light, 0.3);
		vec3 soil = mix(texture(t2, u0).rgb, texture(t3, u0).rgb, g);
		float m = texture(m0, u2).a;                       // BlendTex (edge-strip atlas) on UV set 3
		if (blend_invert) { m = 1.0 - m; }
		col = mix(soil, grass, m);
	} else if (mode == 2) {
		vec3 rock = texture(t0, uvset(m0_uv == 2 ? 1 : 0, u0, u1, u2)).rgb;
		float g = texture(m1, v_world.xz * 0.05).r;
		vec3 top = mix(texture(t1, u0).rgb, has_t2 ? texture(t2, u0).rgb : texture(t1, u0).rgb, g);
		float m = texture(m0, u2).a;
		col = mix(rock, top, m);
	} else if (mode == 3) {
		vec2 tu = u0 * uv_a.xy + uv_a.zw;
		vec4 a = texture(t0, tu);
		alpha = a.a;
		float lift = has_t2 ? texture(t2, tu).r : 1.0;
		if (tree_colour) {
			// FieldTreeShader02: Texture01 is the leaves' own colour, Texture02 a greyscale shading map on the same UVs
			col = a.rgb * mix(0.8, 1.2, texture(t1, tu).r);
			// the texture's clump bottoms are near black; under our light they read as black blades (OURS: a floor)
			col = max(col, vec3(0.07, 0.2, 0.1));
		} else {
			// FieldTreeShader04 / 05: Texture02 is a vertical colour ramp, opaque in its top half only (below it is
			// padding); Texture03's leaf shading picks the row (bright leaves at the top). The old lookup (1 - lift x
			// vertex red) landed in the padding where vertex red is 0 and drew grey-teal canopies (OURS: the mapping)
			col = texture(t1, vec2(0.5, clamp(0.04 + (1.0 - lift) * 0.42, 0.02, 0.48))).rgb;
			col = mix(col, a.rgb * 1.75, 0.22);
		}
		if (abs(color_a.r - color_a.g) + abs(color_a.g - color_a.b) > 0.05) {
			float lum = dot(col, vec3(0.299, 0.587, 0.114));
			col = mix(col, vec3(lum) * color_a, 0.88);
		} else {
			col *= color_a;
		}
		vc = vec4(1.0);
		if (see_r > 0.0) {
			vec3 seg = see_to - see_from;
			float t = clamp(dot(v_world - see_from, seg) / dot(seg, seg), 0.0, 1.0);
			float d = length(v_world - (see_from + seg * t));
			float k = (1.0 - smoothstep(see_r * 0.55, see_r, d)) * step(t, 0.90);
			ivec2 f = ivec2(FRAGCOORD.xy) % 4;
			int x0 = f.x % 2;
			int y0 = f.y % 2;
			int x1 = f.x / 2;
			int y1 = f.y / 2;
			int b2 = ((x0 + y0) % 2) * 2 + y0;
			int b1 = ((x1 + y1) % 2) * 2 + y1;
			float bayer = (float(b2 * 4 + b1) + 0.5) / 16.0;
			if (k * (see_full ? 1.02 : 0.72) > bayer) {
				discard;
			}
		}
	} else if (mode == 4) {
		// FieldGrassShader01 / 02: opaque ground (TextureMap01 / 02 by green_blend). green_hikari ("green light") is a
		// highlight pattern of blade shapes, not transparency (read as alpha it holed Viridian Forest's floor and edged
		// Pallet's lawns as rectangles): a faint lift where it's set (strength OURS).
		float g = texture(m1, v_world.xz * 0.05).r;
		col = mix(texture(t0, u0).rgb, has_t1 ? texture(t1, u0).rgb : texture(t0, u0).rgb, g);
		if (deco) {
			alpha = deco_set2 ? texture(m0, vec2(u1.x, 1.0 - u1.y)).a : texture(m0, u0).a;     // decoration cards (grassdecoration atlas): bush tufts, edges, flowers, cut out
		} else {
			col *= 1.0 + texture(m0, u1).a * 0.08;
			alpha = 1.0;
		}
	} else if (mode == 5) {
		vec4 a = texture(t0, u0);
		alpha = a.a;
		col = has_t1 ? texture(t1, u0).rgb : a.rgb;
	} else if (mode == 6) {
		float g = texture(m1, v_world.xz * 0.05).r;
		col = mix(texture(t0, u0).rgb, has_t1 ? texture(t1, u0).rgb : texture(t0, u0).rgb, g);
		// the blade mask (alpha01, two rows of tufts) on UV set 2 runs the other way in V: read straight, the cards sampled
		// the gap between the rows and stood as half-transparent slabs on the ledges
		alpha = texture(m0, vec2(u1.x, 1.0 - u1.y)).a;
	} else if (mode == 7) {
		float w = texture(t0, u0).r;
		col = mix(color_b, color_a, w);
		col *= mix(1.08, 0.88, clamp(u0.y, 0.0, 1.0));
	} else if (mode == 8) {
		vec2 p = v_world.xz * 0.12;
		float n1 = texture(t0, p + scroll.xy * TIME * 0.02).r;
		float n2 = texture(t1, p * 0.8 + scroll.zw * TIME * 0.02).r;
		float fres = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
		col = mix(color_a, color_b, clamp(fres + 0.25, 0.0, 1.0));
		col += vec3(max(n1, n2)) * 0.35 + vec3(pow(max(n1 * n2, 0.0), 2.5) * 0.45);
		if (shore) {
			float sh = clamp(u1.x, 0.0, 1.0);
			col = mix(col, vec3(0.42, 0.86, 0.84), sh * 0.75);
			col = mix(col, vec3(1.0), smoothstep(0.86, 0.98, sh) * (0.45 + 0.35 * n1));
		}
		vc = vec4(1.0);
	} else if (mode == 11) {
		vec4 a = texture(t0, u0);
		alpha = a.a;
		col = a.rgb + light_color * texture(t1, u0).r;
	} else if (mode == 12) {
		// FieldForestShadowShader: Viridian Forest's canopy shadow, a white texture whose alpha is the shade; drawn as a
		// translucent dark overlay (darkness OURS)
		col = shadow_color * 0.35;
		alpha = texture(t0, u0).a * 0.6;
		vc = vec4(1.0);
	} else if (mode == 9) {
		vec4 a = texture(t0, u0 + scroll.xy * TIME * 0.02);
		col = vec3(1.0);
		alpha = a.r * a.a;
	}
	col *= vc.rgb;
	if (glow_gain > 0.0) {
		col *= glow_gain * alpha;
	}
	ALBEDO = col;
	if (up_normal) {
		NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	}
	if (alpha_cut > 0.0) {
		ALPHA = alpha;
		ALPHA_SCISSOR_THRESHOLD = alpha_cut;
	}
	if (mode == 8 || mode == 9) {
		v_lit_mul = 1.0;
	}
	// cloud shadows passing over (LightProjMap, world xz)
	float cl = texture(cloud, v_world.xz * cloud_scale * 0.02 + vec2(TIME * 0.004, TIME * 0.002)).r;
	v_lit_mul = mix(1.0, cl, cloud_amount);
}

void light() {
	float ndl = dot(NORMAL, LIGHT);
	float t = texture(toon, vec2(clamp(ndl * 0.5 + 0.5, 0.01, 0.99), 0.5)).r;
	if (mode == 10) {
		if (chara_lt) {
			t = texture(toon, vec2(clamp(ndl * 0.5 + 0.5, 0.01, 0.99), 0.5)).r;   // Let's Go's own light table (lit weight)
		} else {
			t = smoothstep(-0.45, -0.1, ndl);   // characters: lit except the far side (OURS)
		}
	}
	float lit = t * ATTENUATION * v_lit_mul;
	vec3 tint = mix(evening, vec3(1.0), time_of_day);
	vec3 sh = mix(shadow_color * vec3(0.72, 0.62, 0.95), shadow_color, time_of_day);
	if (mode == 10 && has_t2) {
		sh = v_sdw * mix(vec3(0.72, 0.62, 0.95), vec3(1.0), time_of_day);   // the shadow side = the shadow texture
	} else if (mode == 10) {
		sh = mix(vec3(1.0), sh, 0.5);       // characters: half the material's ShadowColor (full strength turned skin salmon; OURS)
	}
	vec3 c = mix(sh, tint, lit);
	DIFFUSE_LIGHT += c * LIGHT_COLOR / PI;
	if (has_light_toon) {
		float h = texture(light_toon, vec2(clamp(ndl * 0.5 + 0.5, 0.01, 0.99), 0.5)).r * ATTENUATION;
		SPECULAR_LIGHT += (light_color + v_hi) * h * LIGHT_COLOR / PI;
	}
	float r = smoothstep(rim.x, max(rim.y, rim.x + 0.001), 1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0)) * rim.z;
	SPECULAR_LIGHT += rim_color * r * lit * 0.5 * LIGHT_COLOR / PI;
}
