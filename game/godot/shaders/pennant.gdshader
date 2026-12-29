// 돛대 끝의 긴 깃발 (#79, Claude가 정한 결정). 바람이 가는 쪽을 글 없이 알려 준다. 로컬 x가 바람이 가는 쪽이다(sailing.gd).
shader_type spatial;
render_mode cull_disabled;
#include "res://shaders/review_mask.gdshaderinc"
uniform float clock = 0.0;
uniform float blow = 1.0; // 바람의 세기. 약하면 처진다
uniform vec2 size = vec2(1.05, 0.12);
uniform vec3 color : source_color = vec3(0.56, 0.16, 0.10); // 꼭두서니로 물들인 붉은 모직

vec3 place(vec2 uv) {
	float s = uv.x;
	float w = sin(s * 9.0 - clock * 11.0) * 0.6 + sin(s * 15.0 - clock * 17.0 + 1.3) * 0.4;
	float droop = (1.0 - min(blow, 1.0)) * 0.55 * s * s;
	return vec3(size.x * s * (1.0 - 0.25 * droop), (0.5 - uv.y) * size.y * (1.0 - 0.72 * s) - droop * size.x - 0.05 * s * s, 0.060 * s * w * min(blow, 1.0));
}

void vertex() {
	vec3 p = place(UV);
	vec3 a = place(UV + vec2(0.02, 0.0));
	vec3 b = place(UV + vec2(0.0, 0.2));
	VERTEX = p;
	NORMAL = normalize(cross(a - p, p - b));
}

void fragment() {
	ALBEDO = color;
	ROUGHNESS = 0.95;
	SPECULAR = 0.1;
	BACKLIGHT = color * 0.5;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; BACKLIGHT = vec3(0.0); EMISSION = rm_color(RM_STRUCTURE); }
}
