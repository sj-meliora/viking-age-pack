// 덕장에 매단 말린 대구 (#21). 그림은 pipeline/structures/beach.py의 fish.png다: UV의 왼쪽 반은 살, 오른쪽 반은 껍질, 위가 꼬리다.
// 꼬리를 장대에 매달아서, 아래로 갈수록 바람에 크게 흔들린다. (Claude가 정한 결정)
shader_type spatial;
render_mode diffuse_burley;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float sway = 0.05; // 머리 쪽 끝이 흔들리는 폭 (m)

void vertex() {
	vec3 w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float s = UV.y * UV.y;
	float gust = 0.6 + 0.4 * sin(TIME * 0.37 + w.x * 0.2);
	VERTEX.z += sway * s * gust * sin(TIME * 1.9 + w.x * 1.7);
	VERTEX.x += sway * 0.35 * s * gust * sin(TIME * 1.4 + w.x * 2.9 + 1.0);
}

void fragment() {
	ALBEDO = texture(tex, UV).rgb * COLOR.rgb;
	ROUGHNESS = 0.72;
	SPECULAR = 0.25;
	// 얇게 마른 살로 볕이 조금 비친다
	BACKLIGHT = vec3(0.16, 0.11, 0.06);
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); BACKLIGHT = vec3(0.0); ROUGHNESS = 1.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
