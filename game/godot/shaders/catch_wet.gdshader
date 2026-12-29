// 물속과 물낯의 물고기와 추 (#62, Claude가 정한 결정). 이 게임의 깊은 물은 불투명한 판이라 물속의 것이 가려진다. 그래서 물을 그린 뒤에
// 겹쳐 그리되, 물속에 든 만큼 물빛에 묻히게 한다: 깊을수록 옅어지고, 낮은 각도로 볼수록 물낯에 비친 하늘에 가린다.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, depth_draw_always;
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/catch.gdshaderinc"
#include "res://shaders/under.gdshaderinc"
uniform float murk = 0.50;   // 물속으로 이만큼(m) 들어가면 63% 묻힌다
uniform vec3 deep : source_color = vec3(0.030, 0.105, 0.135); // sea.gdshader의 deep과 같은 값
varying vec3 wpos;

void vertex() {
	VERTEX = catch_bend(VERTEX);
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	// 물결을 지나 보이는 몸은 조금 일렁인다
	float d = clamp(under_water(wpos), 0.0, 1.5);
	vec3 off = vec3(sin(TIME * 2.3 + wpos.z * 7.0 + wpos.y * 5.0), 0.0, cos(TIME * 1.9 + wpos.x * 8.0)) * 0.018 * d;
	VERTEX += inverse(mat3(MODEL_MATRIX)) * off;
}

void fragment() {
	vec3 c = texture(tex, UV).rgb;
	float d = max(under_water(wpos), 0.0);
	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	float under = smoothstep(0.0, 0.03, d);
	float fres = 0.02 + 0.98 * pow(1.0 - clamp(v.y, 0.0, 1.0), 5.0);
	float keep = exp(-d / murk) * (1.0 - fres);
	ALBEDO = mix(c, mix(deep, c * vec3(0.34, 0.62, 0.60), exp(-d / 0.9)), under);
	ROUGHNESS = mix(0.30, 1.0, under);
	SPECULAR = mix(0.5, 0.0, under);
	ALPHA = mix(1.0, keep, under);
	DEPTH = d > 0.0 ? depth_of(on_water(wpos, CAMERA_POSITION_WORLD), VIEW_MATRIX, PROJECTION_MATRIX) : FRAGCOORD.z;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
