// 먼 밭에 세우는 이삭의 띠 (#19, Claude가 정한 결정). 밭의 윗면은 거의 눕혀져 보여서, 칠한 이삭이 가로줄로 눌려 납작한 판이 된다.
// 줄기가 끝나는 거리부터 낮은 띠를 카메라 쪽으로 세워 이삭의 윤곽을 준다. 멀수록 성기게 세워서 겹쳐 그리는 화소가 늘지 않게 한다.
// INSTANCE_CUSTOM: r 무작위 값, g 작물(0 보리, 1 귀리), b 그림의 자리, a 높이의 배율
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_disabled;

#include "res://shaders/cloud_shadow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
global uniform float wind_strength;
global uniform float fsr_bias;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform sampler2D tex : repeat_enable, filter_linear_mipmap; // crops_edge.png: 평균과의 비율(절반)
uniform sampler2D top_b : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D top_o : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float crop_h = 0.78;
uniform float gain = 0.98;
uniform vec3 night_tone = vec3(1.0); // 밤에 어둡게 하는 정도 (world.gd의 _night_lift, #41)
uniform float cloud_shadow_k = 0.5;
uniform float wide = 2.6;  // 띠의 폭 (m)
uniform float tall = 0.40; // 그림의 높이 (m)
uniform float sunk = 0.17; // 윗면 속에 묻히는 높이 (m)
#include "res://shaders/crop_tint.gdshaderinc"

varying vec3 v_w;
varying vec2 v_q; // 띠 안의 자리: x는 가운데에서 끝까지 -1~1, y는 위에서 아래로 0~1
varying flat float v_kind;
varying flat float v_cd;
varying flat float v_own; // 띠마다 다른 밝기

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec2 to = root.xz - CAMERA_POSITION_WORLD.xz;
	float d = length(to);
	// 거리에 맞춰 성기게: 30 m까지는 모두, 60 m에서는 절반이 선다
	float grow = smoothstep(15.0, 21.0, d) * (1.0 - smoothstep(mix(60.0, 108.0, far_rows), mix(78.0, 126.0, far_rows), d)) * smoothstep(0.0, 0.12, 30.0 / d - INSTANCE_CUSTOM.r);
	float side = UV.x - 0.5;
	float big = far_big(d);
	float up = 1.0 - UV.y;
	vec3 right = normalize(vec3(-to.y, 0.0, to.x));
	float top_y = root.y + crop_h * (0.94 + 0.12 * texture(noise_a, root.xz * 0.05).r);
	vec3 p = vec3(root.x, top_y - sunk * big, root.z) + right * side * wide * big;
	p.y += up * tall * big * INSTANCE_CUSTOM.a * grow;
	float blow = gust_wave(noise_a, root.xz) + breeze(noise_a, root.xz);
	p.xz += vec2(0.872, 0.490) * blow * wind_strength * 0.16 * up;
	VERTEX = grow < 0.01 ? root : p;
	NORMAL = vec3(0.0, 1.0, 0.0);
	v_w = p;
	v_q = vec2(side * 2.0, UV.y);
	v_kind = INSTANCE_CUSTOM.g;
	v_cd = d;
	v_own = 1.0 + far_rows * (fract(INSTANCE_CUSTOM.r * 7.31 + INSTANCE_CUSTOM.b * 3.7) - 0.55) * 0.34 * smoothstep(26.0, 60.0, d);
	// 윗줄이 보리, 뒤집은 아랫줄이 귀리
	UV.x = UV.x * wide / 3.2 + INSTANCE_CUSTOM.b;
}

void fragment() {
	// 띠의 양 끝으로 갈수록 이삭이 낮아져서, 판의 모서리가 보이지 않는다
	float y = v_q.y - 0.75 * smoothstep(0.35, 1.0, abs(v_q.x));
	if (y < 0.004) discard;
	vec4 t = texture(tex, vec2(UV.x, v_kind < 0.5 ? y * 0.5 : 1.0 - y * 0.5), fsr_bias);
	if (t.a < 0.42) discard;
	vec3 c = mix(textureLod(top_b, vec2(0.5), 12.0).rgb, textureLod(top_o, vec2(0.5), 12.0).rgb, v_kind);
	c = far_tone(field_tint(c, v_kind, v_w.xz) * far_gain, v_cd) * v_own;
	float k = row_k(v_cd, abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y * 0.5);
	c *= mix(vec3(1.0), t.rgb * 2.0, k);
	c *= 1.0 - cloud_shadow(v_w) * smoothstep(90.0, 220.0, v_cd) * cloud_shadow_k;
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ALBEDO = c * gain * night_tone;
	ROUGHNESS = 1.0;
	SPECULAR = 0.08;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
