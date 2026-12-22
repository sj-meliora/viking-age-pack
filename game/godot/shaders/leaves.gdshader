// 가까운 나무의 잎(pipeline/vegetation의 잎 카드). 엔진의 기본 재질로는 아래를 향한 잎 뭉치가 하늘의 어두운 아래쪽만 비춰서
// 흐린 날에도 거의 검었고, 뭉치마다 위는 밝은 연두색, 아래는 검은색으로 갈려 브로콜리처럼 보였다 (#28, Claude가 정한 결정)
shader_type spatial;
render_mode cull_back, diffuse_lambert_wrap, specular_schlick_ggx;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float tone = 1.0;
uniform float lift = 0.6;     // 노멀을 하늘 쪽으로 세우는 정도: 잎은 기운 판이 겹친 것이라, 아래쪽 뭉치도 옆과 위에서 드는 빛을 받는다
uniform float through = 0.55; // 해를 등진 잎이 통과시키는 빛
uniform float shade_k = 1.0;  // 꼭짓점 색에 든 수관 속의 그늘을 쓰는 정도
uniform float vary = 0.2;     // 뭉치마다의 빛깔과 밝기의 차이
uniform float cut = 0.6;      // 잎 그림을 자르는 문턱: 높일수록 잎 사이의 틈이 벌어진다
uniform vec3 tint = vec3(1.0);  // 종마다의 빛깔: 가문비나무는 구운 색이 거의 검어서 밝힌다
uniform float sway = 1.0;     // 바람에 흔들리는 정도

#include "res://shaders/review_mask.gdshaderinc"
global uniform float fsr_bias;
global uniform float wind_strength;

varying vec3 v_wp;

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wp = wp;
	// 바람: 가지가 느리게 오가고 잎이 잘게 떤다. 줄기(껍질)는 움직이지 않으므로 줄기에서 먼 잎일수록 크게 움직인다
	float reach = clamp(length(VERTEX.xz) / 2.5, 0.0, 1.0);
	float ph = dot(wp, vec3(0.55, 0.35, 0.45));
	float slow = sin(TIME * 1.1 + ph * 0.35) * 0.6 + sin(TIME * 1.9 + ph * 0.8) * 0.4;
	float fine = sin(TIME * 5.3 + ph * 4.1) * 0.5 + sin(TIME * 7.1 + ph * 6.3) * 0.5;
	vec3 off = vec3(0.8, 0.0, 0.45) * (slow * 0.055 * reach + fine * 0.012) + vec3(0.0, 1.0, 0.0) * (slow * 0.02 * reach + fine * 0.008);
	VERTEX += (inverse(MODEL_MATRIX) * vec4(off * wind_strength * sway, 0.0)).xyz;
	NORMAL = normalize(NORMAL + vec3(0.0, lift, 0.0));
}

void fragment() {
	vec4 c = texture(color_tex, UV, fsr_bias);
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = cut;
	vec3 col = c.rgb * tint * mix(vec3(1.0), COLOR.rgb, shade_k);
	// 뭉치마다 빛깔이 조금씩 다르다: 어떤 가지는 누렇고 어떤 가지는 푸르다
	float n = sin(v_wp.x * 1.7 + v_wp.y * 1.1) * sin(v_wp.y * 1.9 - v_wp.z * 1.3) * 0.5 + sin(v_wp.x * 0.6 - v_wp.z * 0.8 + v_wp.y * 0.5) * 0.5;
	col *= 1.0 + n * vary;
	col = mix(col, col * vec3(1.18, 1.0, 0.72), clamp(n, 0.0, 1.0) * vary * 2.0);
	ALBEDO = col * tone;
	NORMAL_MAP = texture(normal_tex, UV, fsr_bias).rgb;
	ROUGHNESS = 0.85;
	SPECULAR = 0.2;
	BACKLIGHT = col * vec3(1.05, 1.0, 0.6) * through;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_OTHER); }
}
