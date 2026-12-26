// 밭의 윗면: 멀리서 본 보리와 귀리. 카메라 가까이에서는 낮게 내려앉아 줄기 사이의 어두운 속이 된다 (crops.gd). (#19)
// UV.x는 작물(0 보리, 1 귀리), UV.y는 가장자리에서 0, 안에서 1이다.
shader_type spatial;
render_mode world_vertex_coords, diffuse_lambert_wrap, specular_disabled;

#include "res://shaders/cloud_shadow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
global uniform float wind_strength;
global uniform float fsr_bias;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform sampler2D top_b : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D top_o : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D mask_tex : repeat_disable, filter_linear; // farm_crops.png: R 보리, G 귀리
uniform vec4 mask_rect;
uniform float crop_h = 0.78;     // 이삭의 높이 (m)
uniform float near_h = 0.22;     // 가까이에서 내려앉는 높이의 몫
uniform float gain = 0.98;
uniform vec3 night_tone = vec3(1.0); // 밤에 어둡게 하는 정도 (world.gd의 _night_lift, #41)
uniform float cloud_shadow_k = 0.5; // 땅(terrain.gdshader)과 같은 구름의 그늘
uniform float edge_on = 1.0; // 이삭 띠를 세웠는가 (시험용: --edges=0이면 0)
#include "res://shaders/crop_tint.gdshaderinc"

varying vec3 v_w;
varying float v_far;

void vertex() {
	float d = distance(VERTEX.xz, CAMERA_POSITION_WORLD.xz);
	v_far = smoothstep(10.0, 21.0, d);
	float h = crop_h * mix(near_h, 1.0, v_far);
	h *= 0.94 + 0.12 * texture(noise_a, VERTEX.xz * 0.05).r;
	VERTEX.y += UV.y * h;
	v_w = VERTEX;
	NORMAL = normalize(mix(vec3(0.0, 1.0, 0.0), NORMAL, 0.5));
}

void fragment() {
	vec2 p = v_w.xz;
	// 1 m 격자의 가장자리는 톱니가 되므로 밭의 그림으로 자른다. 멀리서는 톱니가 화소보다 작아서 자르지 않아도 된다
	if (v_far < 0.99) {
		vec2 m = textureLod(mask_tex, (p - mask_rect.xy) / mask_rect.zw, 0.0).rg;
		if (m.r + m.g < 0.5) discard;
	}
	float kind = smoothstep(0.4, 0.6, UV.x);
	vec2 q = mat2(vec2(0.872, 0.490), vec2(-0.490, 0.872)) * p;
	vec3 c = mix(texture(top_b, q * 0.5, fsr_bias).rgb, texture(top_o, q * 0.5, fsr_bias).rgb, kind);
	// 비껴 본 윗면에서는 이삭의 무늬가 가로줄로 눌린다. 25 m 밖의 무늬는 세워 둔 이삭 띠(crop_edge)가 맡고, 윗면은 고른 색으로 간다
	float cd = distance(p, CAMERA_POSITION_WORLD.xz);
	vec3 even = mix(textureLod(top_b, vec2(0.5), 12.0).rgb, textureLod(top_o, vec2(0.5), 12.0).rgb, kind);
	c = mix(c, even, edge_on * smoothstep(20.0, 34.0, cd));
	c = field_tint(c, kind, p) * mix(1.0, far_gain, edge_on * smoothstep(14.0, 24.0, cd));
	c = far_tone(c, cd * edge_on);
	// 띠 사이로 보이는 속은 띠보다 어둡다
	c *= 1.0 - 0.22 * edge_on * smoothstep(17.0, 23.0, cd) * row_k(cd, abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y * 0.5);
	// 가장자리의 비탈은 줄기의 옆면이라 어둡다. 가까이에서는 속이 보인다
	float side = smoothstep(0.25, 0.95, UV.y);
	c *= mix(0.55, 1.0, side);
	c *= mix(vec3(0.42, 0.40, 0.36), vec3(1.0), v_far);
	float cam_d = distance(p, CAMERA_POSITION_WORLD.xz);
	c *= 1.0 - cloud_shadow(v_w) * smoothstep(90.0, 220.0, cam_d) * cloud_shadow_k;
	ALBEDO = c * gain * night_tone;
	ROUGHNESS = 1.0;
	SPECULAR = 0.08; // 기본값이면 비껴 본 먼 밭에 하늘빛이 얹혀 모래밭처럼 허옇게 보인다 (#19)
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
