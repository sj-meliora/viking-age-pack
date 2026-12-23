// 텃밭의 채소: 양배추의 잎(solid 1)과, 엇갈린 판에 그린 콩과 파(solid 0). 꼭짓점 색은 포기 안쪽의 그늘이다.
// 바람에 조금 흔들리고, 주인공이 지나가면 옆으로 비킨다. INSTANCE_CUSTOM.r은 포기마다의 무작위 값이다. (#19)
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;
global uniform float fsr_bias;
uniform sampler2D tex : source_color, repeat_disable, filter_linear_mipmap;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform float hgt = 0.5;    // 포기의 키 (m)
uniform float flex = 0.5;   // 바람과 발길에 휘는 정도
uniform float solid = 0.0;  // 1이면 잎의 면이 보는 쪽으로 빛을 받는다
uniform float gain = 1.0;

varying float v_k;
varying float v_d;
varying float v_up;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = clamp((VERTEX.y - root.y) / hgt, 0.0, 1.0);
	v_up = h;
	v_d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float rnd = INSTANCE_CUSTOM.r;
	float gust = smoothstep(0.35, 0.72, texture(noise_a, root.xz * 0.021 - vec2(TIME * 0.045, TIME * 0.026)).r);
	float bend = (0.15 + gust * 0.8 + 0.22 * sin(TIME * 2.1 + rnd * 6.28)) * wind_strength * flex;
	VERTEX.xz += vec2(0.872, 0.490) * bend * 0.07 * h * h;
	vec2 away = root.xz - hero_pos.xz;
	float push = (1.0 - smoothstep(0.18, 0.55, length(away))) * mix(0.35, 1.0, flex);
	VERTEX.xz += normalize(away + vec2(1e-4)) * push * 0.22 * h;
	VERTEX.y -= push * 0.35 * (VERTEX.y - root.y);
	v_k = mix(0.86, 1.12, fract(rnd * 7.13));
	VERTEX = mix(VERTEX, root, 0.62 * spring_amount); // 봄에는 모종이다 (#33)
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), mix(0.55, 0.25, solid)));
}

void fragment() {
	// 판에 그린 포기는 앞뒤가 같은 빛을 받는다. 잎은 뒷면이면 노멀이 뒤집힌 채로 두어 그늘이 진다
	if (!FRONT_FACING && solid < 0.5) NORMAL = -NORMAL;
	vec4 c = texture(tex, UV, fsr_bias);
	if (c.a < mix(0.45, 0.20, smoothstep(4.0, 22.0, v_d))) discard;
	ALBEDO = season_green(c.rgb, fract(v_k * 17.0), mix(0.75, 0.30, solid)) * mix(1.0, COLOR.r, 0.75) * v_k * gain; // 콩과 파는 누렇게 마르고, 양배추는 푸르다
	AO = COLOR.r;
	AO_LIGHT_AFFECT = 0.35;
	ROUGHNESS = mix(1.0, 0.62, solid);
	SPECULAR = 0.25 * solid;
	BACKLIGHT = c.rgb * 0.30 * COLOR.r;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); SPECULAR = 0.0; ROUGHNESS = 1.0; EMISSION = rm_color(RM_GRASS); }
}
