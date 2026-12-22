// 풀잎 다발: 바람에 흔들리고, 주인공이 지나가면 옆으로 눕는다.
// 색은 참고 그림(references/farm-summer.jpg)의 풀밭처럼, 짙은 풀빛의 다발 사이에 누렇게 마른 무리가 얼룩진다.
// 다발마다 키와 색이 다르고, 빽빽한 무리는 서로 가려서 어둡다.
// 메시의 UV.y는 잎의 높이(0은 뿌리, 1은 끝), INSTANCE_CUSTOM은 다발마다의 무작위 값이다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;

// 풀의 무리(#31)를 나누면서 화면의 풀이 어두워져서, 밑동과 끝을 조금 밝히고 밑동의 그늘을 줄였다 (L 35.6 → 37.7)
uniform vec3 base_color : source_color = vec3(0.16, 0.21, 0.07);
uniform vec3 tip_a : source_color = vec3(0.31, 0.41, 0.11);
uniform vec3 tip_b : source_color = vec3(0.45, 0.48, 0.15);
uniform vec3 dry : source_color = vec3(0.56, 0.50, 0.27);
uniform sampler2D patch_noise : repeat_enable, filter_linear_mipmap;
uniform float fade_start = 16.0;
uniform float fade_end = 26.0;

varying float v_h;
varying vec3 v_col;

void vertex() {
	vec3 wpos = VERTEX; // world_vertex_coords: VERTEX는 세계 좌표다
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = UV.y;
	v_h = h;
	float rnd = INSTANCE_CUSTOM.r;

	// 멀어지면 잎을 줄여서, 풀이 끝나는 자리가 갑자기 보이지 않게 한다
	float cam_d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float shrink = 1.0 - smoothstep(fade_start, fade_end, cam_d);

	// 바람: 크게 밀려오는 물결과 잎마다의 작은 떨림
	float t = TIME;
	float gust = texture(patch_noise, root.xz * 0.025 + vec2(t * 0.035, t * 0.02)).r;
	float wave = sin(t * 1.9 + dot(root.xz, vec2(0.35, 0.22)) + rnd * 6.28) * 0.5 + 0.5;
	float flutter = sin(t * 7.0 + rnd * 40.0) * 0.15;
	float bend = (gust * 1.3 + wave * 0.5 + flutter) * wind_strength;
	vec2 wind_dir = normalize(vec2(0.8, 0.45));
	vec3 off = vec3(wind_dir.x, 0.0, wind_dir.y) * bend * 0.07;

	// 주인공이 밟고 지나가면 다발이 바깥으로 눕는다
	vec2 away = root.xz - hero_pos.xz;
	float d = length(away);
	float push = (1.0 - smoothstep(0.15, 0.62, d));
	off.xz += normalize(away + vec2(1e-4)) * push * 0.14;
	off.y -= push * 0.07;

	float hh = h * h;
	wpos += off * hh;
	wpos.y = root.y + (wpos.y - root.y) * shrink;
	VERTEX = wpos;

	// 잎의 빛: 다발마다 끝의 색과 마른 정도가 조금씩 다르다
	float patchv = texture(patch_noise, root.xz * 0.045).r;
	float patch2 = texture(patch_noise, root.xz * 0.19 + 0.5).r;
	vec3 tip = mix(tip_a, tip_b, clamp(patchv * 1.4 - 0.3 + (rnd - 0.5) * 0.5, 0.0, 1.0));
	tip = mix(tip, dry, smoothstep(0.62, 0.88, patchv * 0.8 + patch2 * 0.35 + rnd * 0.1) * 0.4);
	// 다발마다 밝기가 다르고, 빽빽한 무리(patch2가 낮은 곳)는 어둡다
	tip *= mix(0.84, 1.06, rnd) * mix(0.86, 1.04, smoothstep(0.2, 0.6, patch2));
	v_col = tip;
	// 빛을 받는 방향은 잎의 면보다 위쪽에 가깝게 해서, 잎이 면마다 번쩍이지 않게 한다
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.7));
}

void fragment() {
	// 양면으로 그리는 잎의 뒷면도 앞면과 같은 법선을 쓴다 (Godot은 뒷면의 법선을 뒤집는다)
	if (!FRONT_FACING) NORMAL = -NORMAL;
	float h = v_h;
	vec3 col = mix(base_color, v_col, smoothstep(0.05, 0.9, h));
	// 다발의 아래쪽은 서로 가려서 어둡다
	float ao = mix(0.68, 1.0, smoothstep(0.0, 0.8, h));
	ALBEDO = col * ao;
	ROUGHNESS = 0.85;
	SPECULAR = 0.08;
	BACKLIGHT = v_col * 0.3 * h;
	AO = ao;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_GRASS); }
}
