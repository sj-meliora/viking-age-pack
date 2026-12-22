// 폭포의 물보라: 바닥에서 피어오르는 흰 안개. 카메라를 향하는 판에 부드러운 얼룩을 그리고, 천천히 위로 흐른다.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_lambert, specular_disabled, unshaded;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 mist_col : source_color = vec3(0.86, 0.89, 0.92);
uniform float strength = 0.34;

void vertex() {
	// 카메라를 향하되 세로는 세운 채로 둔다
	vec3 up = vec3(0.0, 1.0, 0.0);
	vec3 to_cam = normalize(vec3(INV_VIEW_MATRIX[3].x, 0.0, INV_VIEW_MATRIX[3].z) - vec3(MODEL_MATRIX[3].x, 0.0, MODEL_MATRIX[3].z));
	vec3 right = normalize(cross(up, to_cam));
	vec3 wp = MODEL_MATRIX[3].xyz + right * VERTEX.x + up * VERTEX.y;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(wp, 1.0);
}

void fragment() {
	if (review_mask > 0.5) discard;
	vec2 uv = UV;
	float r = length((uv - vec2(0.5, 0.72)) * vec2(1.6, 1.25));
	float shape = 1.0 - smoothstep(0.15, 0.62, r);
	// 흐린 밉맵에서 읽는다: 고운 단계를 읽으면 안개가 구겨진 종잇조각처럼 보였다 (#30, Claude가 정한 결정)
	float n = textureLod(noise_b, uv * vec2(0.42, 0.30) + vec2(0.0, TIME * 0.018), 3.0).r * 0.65
		+ textureLod(noise_b, uv * vec2(0.95, 0.70) + vec2(TIME * 0.008, TIME * 0.036), 2.5).r * 0.45;
	float a = shape * shape * smoothstep(0.25, 0.85, n) * strength;
	ALBEDO = mist_col;
	ALPHA = a;
}
