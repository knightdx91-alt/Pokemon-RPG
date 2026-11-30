// DS-style 3D material (NitroSDK lighting + texture modulation), for models converted from NSBMD.
// Per vertex, like the DS geometry engine:
//   colour = emission + sum over enabled lights i ( diffuse * light_i * max(0, -L_i . N) + ambient * light_i )
// clamped to 1 per channel and kept at the DS's 5-bit precision; specular is 0 on every title material
// (not implemented). Texture modulation then multiplies texel by vertex colour, alpha = material alpha x
// texel alpha (alpha 0 is not drawn, as the DS's default alpha test), and the result is cut to the 3D
// engine's 6-bit-per-channel output. Lights are world-space directions (NNS sends them under the camera
// matrix, which is the same space normals end up in).
shader_type spatial;
// Solid surfaces: depth-sorted, texels with alpha 0 cut out.
render_mode unshaded, cull_back, depth_draw_opaque;
#include "res://shaders/ds_lit.gdshaderinc"
