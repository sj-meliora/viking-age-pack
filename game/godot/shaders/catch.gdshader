// 배에 실었거나 덕장에 건 물고기 (#62). 젖은 비늘이라 반들거린다.
shader_type spatial;
render_mode cull_disabled, diffuse_burley;
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/catch.gdshaderinc"

void vertex() { VERTEX = catch_bend(VERTEX); }

void fragment() {
	vec3 c = texture(tex, UV).rgb;
	ALBEDO = c * mix(1.0, 0.66, smoothstep(0.30, 0.65, dot(c, vec3(0.2126, 0.7152, 0.0722)))); // 흰 배가 햇볕에서 하얗게 뜨지 않게 밝은 곳만 낮춘다
	ROUGHNESS = 0.36;
	SPECULAR = 0.45;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
