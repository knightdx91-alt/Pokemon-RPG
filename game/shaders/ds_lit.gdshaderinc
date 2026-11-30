
uniform sampler2D tex : source_color, filter_nearest, repeat_enable;
uniform bool has_tex = true;
uniform vec3 diffuse = vec3(0.8);
uniform vec3 ambient = vec3(0.0);
uniform vec3 emission = vec3(0.0);
uniform int lights_on = 0;                 // bit i = light i enabled (polygon attributes bits 0-3)
uniform float mat_alpha = 1.0;             // polygon alpha / 31
uniform bool use_vertex_color = false;     // no lights: the vertex colour (or diffuse) is the colour
uniform vec3 light_dir[4];
uniform vec3 light_color[4];
uniform vec2 uv_offset = vec2(0.0);        // texture SRT animation (translation)
uniform vec2 uv_scale = vec2(1.0);

varying vec3 lit;

vec3 q5(vec3 c) { return floor(clamp(c, 0.0, 1.0) * 31.0 + 0.5) / 31.0; }

void vertex() {
	vec3 n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 c = emission;
	if (lights_on == 0) {
		c = use_vertex_color ? COLOR.rgb : diffuse;
	} else {
		for (int i = 0; i < 4; i++) {
			if ((lights_on & (1 << i)) != 0) {
				float d = max(0.0, -dot(normalize(light_dir[i]), n));
				c += diffuse * light_color[i] * d + ambient * light_color[i];
			}
		}
	}
	lit = q5(c);
	UV = UV * uv_scale + uv_offset;
}

void fragment() {
	vec4 t = has_tex ? texture(tex, UV) : vec4(1.0);
	// DS modulation in 6-bit units: ((t + 1) * (v + 1) - 1) / 64
	vec3 t6 = floor(t.rgb * 63.0 + 0.5);
	vec3 v6 = floor(lit * 63.0 + 0.5);
	vec3 rgb = (((t6 + 1.0) * (v6 + 1.0)) - 1.0) / 64.0 / 63.0;
	float a = t.a * mat_alpha;
	if (a < 1.0 / 62.0) discard;
	ALBEDO = floor(clamp(rgb, 0.0, 1.0) * 63.0 + 0.5) / 63.0;
#ifdef DS_BLEND
	ALPHA = a;
#endif
}
