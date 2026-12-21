// 바위: 세 방향에서 비춘 노이즈로 얼룩과 결을 만들고, 위를 보는 면에 이끼와 지의류를 얹는다.
shader_type spatial;
render_mode diffuse_burley;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 stone_a : source_color = vec3(0.52, 0.50, 0.46);
uniform vec3 stone_b : source_color = vec3(0.33, 0.33, 0.32);
uniform vec3 moss : source_color = vec3(0.20, 0.27, 0.07);
uniform vec3 lichen : source_color = vec3(0.68, 0.66, 0.52);
uniform float moss_amount = 1.0;

varying vec3 wpos;
varying vec3 wnorm;

vec3 tri_w(vec3 n) {
	vec3 b = pow(abs(n), vec3(4.0));
	return b / (b.x + b.y + b.z);
}

float tri(sampler2D t, vec3 p, vec3 b, float s) {
	return texture(t, p.yz * s).r * b.x + texture(t, p.xz * s).r * b.y + texture(t, p.xy * s).r * b.z;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 b = tri_w(wnorm);
	float n1 = tri(noise_a, wpos, b, 0.18);
	float n2 = tri(noise_b, wpos, b, 0.9);
	float n3 = tri(noise_b, wpos, b, 3.7);
	vec3 col = mix(stone_b, stone_a, smoothstep(0.3, 0.75, n1 * 0.7 + n2 * 0.4));
	col *= 0.8 + 0.4 * n3;
	// 위를 보는 면의 이끼, 옆면의 지의류 얼룩
	float up = wnorm.y;
	// 이끼는 비가 고이는 꼭대기에만 얼룩으로 앉는다
	float m = smoothstep(0.72, 0.92, up + (n2 - 0.5) * 0.45) * smoothstep(0.35, 0.6, n1 + n3 * 0.3) * moss_amount;
	col = mix(col, moss * (0.7 + 0.6 * n3), m);
	float l = smoothstep(0.62, 0.78, n2 + n3 * 0.15) * (1.0 - m);
	col = mix(col, lichen, l * 0.6);
	// 땅에 닿는 아래쪽은 흙이 묻어 어둡다
	col *= mix(0.55, 1.0, smoothstep(0.0, 0.35, wpos.y));
	ALBEDO = col;
	ROUGHNESS = mix(0.82, 0.95, m);
	vec3 nx = texture(detail_normal, wpos.yz * 0.7).rgb;
	vec3 ny = texture(detail_normal, wpos.xz * 0.7).rgb;
	vec3 nz = texture(detail_normal, wpos.xy * 0.7).rgb;
	NORMAL_MAP = nx * b.x + ny * b.y + nz * b.z;
	NORMAL_MAP_DEPTH = 1.6;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_ROCKS); }
}
