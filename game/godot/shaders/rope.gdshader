// 감긴 밧줄 (pipeline/structures/rope.py). 줄과 꼬임은 모형이 아니라 그림에 있다. (#22, Claude가 정한 결정)
// 줄 하나가 몇 화소보다 가늘어지면 무늬를 평균색으로 녹인다. 녹이지 않으면 걸을 때 밝은 줄과 어두운 틈이 화소마다 번갈아 걸려 일렁인다
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float calm_lo = 0.16;  // 한 화소에 줄이 이만큼(바퀴) 들어오면 녹이기 시작한다 (줄 하나가 6화소)
uniform float swept = 0.0;     // 사람이 탄 배의 밧줄에서는 눈을 털어 낸다 (hull.gdshader와 같이)
uniform float calm_hi = 0.42;  // 여기에서 다 녹인다 (줄 하나가 2.4화소)
global uniform float fsr_bias;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"

void fragment() {
	float far_k = smoothstep(calm_lo, calm_hi, length(vec2(dFdx(UV.y), dFdy(UV.y))) * 6.0);
	vec3 c = mix(texture(color_tex, UV, fsr_bias).rgb, textureLod(color_tex, UV, 5.6).rgb, far_k);
	ALBEDO = c * COLOR.rgb;
	NORMAL_MAP = texture(normal_tex, UV, fsr_bias).rgb;
	NORMAL_MAP_DEPTH = 1.0 - far_k;
	if (snow_amount > 0.001) ALBEDO = mix(ALBEDO, SNOW_COL, snow_on((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y, dot(c, vec3(0.4)), 0.5, 0.8) * (1.0 - swept));
	ROUGHNESS = 0.92;
	SPECULAR = 0.2;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
