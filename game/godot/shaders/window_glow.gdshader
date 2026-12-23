shader_type spatial;
// 창의 구멍 안쪽에 고인 화덕의 빛 (#39, scripts/dusk_lights.gd). 아래쪽이 불에 가까워 밝다
render_mode blend_add, unshaded, cull_back, depth_draw_never, shadows_disabled;
#include "res://shaders/review_mask.gdshaderinc"
uniform float k = 0.0;

void fragment() {
	if (review_mask > 0.5) discard;
	vec2 q = abs(UV - 0.5) * 2.0;
	float e = (1.0 - smoothstep(0.55, 1.0, q.x)) * (1.0 - smoothstep(0.55, 1.0, q.y));
	ALBEDO = vec3(0.150, 0.052, 0.013) * mix(0.25, 1.5, UV.y * UV.y) * (0.35 + 0.65 * e) * k;
}
