// 지붕에 두껍게 쌓인 눈 (scripts/roof_snow.gd, #33, Claude가 정한 결정)
shader_type spatial;
render_mode cull_back, diffuse_lambert_wrap, specular_schlick_ggx;
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
varying vec3 v_w;
varying vec3 v_n;

void vertex() {
	v_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_n = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
}

void fragment() {
	vec2 q = v_w.xz + vec2(v_w.y * 0.35, v_w.y * 0.6);
	float a = texture(noise_a, q * 0.13).r;
	float b = texture(noise_b, q * 0.55).r;
	ALBEDO = SNOW_COL * (0.93 + 0.10 * a);
	// 바람이 다진 결: 완만한 기울기만 준다
	const float e = 0.10;
	float hx = texture(noise_b, q * 0.55 + vec2(e * 0.55, 0.0)).r - b;
	float hz = texture(noise_b, q * 0.55 + vec2(0.0, e * 0.55)).r - b;
	vec3 n = normalize(normalize(v_n) + vec3(-hx, 0.0, -hz) * 0.9);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ROUGHNESS = SNOW_ROUGH;
	SPECULAR = SNOW_SPEC;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
