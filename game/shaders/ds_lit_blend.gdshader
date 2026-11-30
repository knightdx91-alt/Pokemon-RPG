// Translucent version of ds_lit.gdshader (translucent textures, polygon alpha < 31, fades).
shader_type spatial;
render_mode unshaded, cull_back, blend_mix, depth_draw_opaque;
#define DS_BLEND
#include "res://shaders/ds_lit.gdshaderinc"
