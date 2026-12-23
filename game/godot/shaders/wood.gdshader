// 비바람에 바랜 나무: 길이 방향(물체의 y)으로 늘인 노이즈로 결을 만든다.
shader_type spatial;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 light_wood : source_color = vec3(0.52, 0.47, 0.40);
uniform vec3 dark_wood : source_color = vec3(0.26, 0.22, 0.18);

varying vec3 lpos;
varying vec3 lnorm;
varying float wy;

void vertex() {
	lpos = VERTEX;
	lnorm = NORMAL;
	wy = (MODEL_MATRIX * vec4(VERTEX, 1.0)).y;
}

void fragment() {
	vec2 q = abs(lnorm.x) > abs(lnorm.z) ? lpos.zy : lpos.xy;
	float g = texture(noise_b, vec2(q.x * 6.0, q.y * 0.35)).r;
	float g2 = texture(noise_b, vec2(q.x * 22.0, q.y * 1.3) + 0.5).r;
	vec3 col = mix(dark_wood, light_wood, smoothstep(0.25, 0.75, g * 0.7 + g2 * 0.4));
	col *= mix(0.6, 1.0, smoothstep(0.0, 0.25, wy));
	ALBEDO = col;
	ROUGHNESS = 0.88;
	SPECULAR = 0.3; // 적지 않으면 0.5라서 비껴 본 면이 하늘빛을 얹고 허옇게 뜬다
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
