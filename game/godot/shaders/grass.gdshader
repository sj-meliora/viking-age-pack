// 풀잎 다발: 바람에 흔들리고, 주인공이 지나가면 옆으로 눕는다.
// 색은 참고 그림(references/farm-summer.jpg)의 풀밭처럼, 짙은 풀빛의 다발 사이에 누렇게 마른 무리가 얼룩진다.
// 다발마다 키와 색이 다르고, 빽빽한 무리는 서로 가려서 어둡다.
// 메시의 UV.y는 잎의 높이(0은 뿌리, 1은 끝), INSTANCE_CUSTOM은 다발마다의 무작위 값이다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
#include "res://shaders/meadow.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;

// 풀의 무리(#31)를 나누면서 화면의 풀이 어두워져서, 밑동과 끝을 조금 밝히고 밑동의 그늘을 줄였다 (L 35.6 → 37.7)
// 그 뒤 참고 그림의 풀밭(색상각 105~107도)보다 초록에 치우쳐 있어서(119~125도), 색상을 누런 쪽으로 10도 돌리고 밝기를
// 1.08배, 색도를 0.85배로 바꿨다 (#29, Claude가 정한 결정)
uniform vec3 base_color : source_color = vec3(0.209, 0.227, 0.103);
uniform vec3 tip_a : source_color = vec3(0.402, 0.438, 0.179);
uniform vec3 tip_b : source_color = vec3(0.539, 0.516, 0.246);
uniform vec3 dry : source_color = vec3(0.554, 0.501, 0.298);
uniform sampler2D patch_noise : repeat_enable, filter_linear_mipmap;
uniform float px_w = 0.0011;  // 잎의 폭의 아래 끝: 거리(m)마다의 반폭(m). 폰의 0.5배 화면에서 한 화소쯤이다
uniform float root_k = 0.55;   // 밑동의 색에 잎의 색이 섞이는 양. 밑동이 검으면 다발이 땅에 꽂힌 것처럼 보인다 (#31)
uniform float root_ao = 0.86;  // 밑동의 그늘
uniform float wind_k = 0.60;     // 바람이 지나가는 자리가 밝아지는 정도. 땅의 칠(terrain.gdshader)과 같은 값을 쓴다
uniform float roof = 0.0;       // 뗏장 지붕의 풀: 주인공에게 밟히지 않고, 물이 잘 빠져서 조금 더 말랐다
uniform float fade_start = 16.0;
uniform float fade_end = 26.0;
uniform float near_start = -2.0; // 이보다 가까우면 0으로 줄인다 (멀리서만 서는 키 큰 다발, #31)
uniform float near_end = -1.0;

varying float v_h;
varying vec3 v_col;
varying vec3 v_base; // 밑동의 색

void vertex() {
	vec3 wpos = VERTEX; // world_vertex_coords: VERTEX는 세계 좌표다
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = UV.y;
	v_h = h;
	float rnd = INSTANCE_CUSTOM.r;

	// 멀어지면 잎을 줄여서, 풀이 끝나는 자리가 갑자기 보이지 않게 한다
	float cam_d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float shrink = (1.0 - smoothstep(fade_start, fade_end, cam_d)) * smoothstep(near_start, near_end, cam_d);

	// 바람: 크게 밀려오는 물결과 잎마다의 작은 떨림
	float t = TIME;
	float blow = gust_wave(patch_noise, root.xz); // 지나가는 센 바람
	float gust = blow + breeze(patch_noise, root.xz);
	float wave = sin(t * 1.9 + dot(root.xz, vec2(0.35, 0.22)) + rnd * 6.28) * 0.5 + 0.5;
	float flutter = sin(t * 5.0 + rnd * 40.0) * (0.04 + 0.16 * blow);
	float bend = (0.32 + gust * 3.0 + wave * (0.26 + 0.30 * blow) + flutter) * wind_strength;
	vec3 off = vec3(WIND_DIR.x, 0.0, WIND_DIR.y) * bend * 0.07;

	// 주인공이 밟고 지나가면 다발이 바깥으로 눕는다
	vec2 away = root.xz - hero_pos.xz;
	float d = length(away);
	float push = (1.0 - smoothstep(0.15, 0.62, d)) * (1.0 - roof);
	off.xz += normalize(away + vec2(1e-4)) * push * 0.14;
	off.y -= push * 0.07;

	// 멀리 있는 가는 잎은 화소보다 가늘어져 반짝이므로, 화소 하나쯤의 폭까지 넓힌다
	vec3 sd = normalize(cross(vec3(0.0, 1.0, 0.0), NORMAL) + vec3(1e-5));
	wpos += sd * (UV.x - 0.5) * 2.0 * max(cam_d * px_w - 0.006, 0.0);
	float hh = h * h;
	wpos += off * hh;
	wpos.y = root.y + (wpos.y - root.y) * shrink;
	if (snow_amount > 0.001) {
		// 눈 위로는 풀이 무성하던 자리의 키 큰 줄기만 무리 지어 솟는다. 나머지는 눈에 묻힌다
		float up_k = smoothstep(0.50, 0.64, texture(patch_noise, root.xz * 0.062 + 0.21).r + (rnd - 0.5) * 0.20);
		wpos.y = root.y + (wpos.y - root.y) * mix(1.0, up_k * (0.6 + 0.8 * fract(rnd * 5.7)), snow_amount) - 0.03 * snow_amount * (1.0 - up_k);
	}
	VERTEX = wpos;

	// 잎의 빛: 다발마다 끝의 색과 마른 정도가 조금씩 다르다
	float patchv = texture(patch_noise, root.xz * 0.045).r;
	float patch2 = texture(patch_noise, root.xz * 0.19 + 0.5).r;
	vec3 tip = mix(tip_a, tip_b, clamp(patchv * 1.4 - 0.3 + (rnd - 0.5) * 0.5, 0.0, 1.0));
	tip = mix(tip, dry, smoothstep(0.62, 0.88, patchv * 0.8 + patch2 * 0.35 + rnd * 0.1) * 0.4);
	// 다발마다 밝기가 다르고, 빽빽한 무리(patch2가 낮은 곳)는 어둡다
	tip *= mix(0.84, 1.06, rnd) * mix(0.86, 1.04, smoothstep(0.2, 0.6, patch2));
	tip = mix(tip, mix(tip_b, dry, 0.5), 0.35 * roof);
	v_col = meadow_tint(patch_noise, root.xz, tip);
	v_col *= 1.0 + wind_k * blow * wind_strength * (1.0 - snow_amount); // 누운 잎은 옆면이 하늘을 받아 밝다 (#32)
	v_base = season_green(base_color, rnd, 0.8);
	// 겨울: 눈 위로 마른 줄기만 솟는다. 다발의 아래쪽은 눈에 묻혀서 짧고, 빛깔은 바랜 밀짚색이다 (#33)
	if (snow_amount > 0.001) {
		float gy = dot(v_col, vec3(0.30, 0.59, 0.11));
		v_col = mix(v_col, gy * mix(vec3(1.38, 1.02, 0.56), vec3(1.18, 0.88, 0.58), rnd), snow_amount);
	}
	// 빛을 받는 방향은 잎의 면보다 위쪽에 가깝게 해서, 잎이 면마다 번쩍이지 않게 한다
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.7));
}

void fragment() {
	// 양면으로 그리는 잎의 뒷면도 앞면과 같은 법선을 쓴다 (Godot은 뒷면의 법선을 뒤집는다)
	if (!FRONT_FACING) NORMAL = -NORMAL;
	float h = v_h;
	vec3 col = mix(mix(v_base, v_col, root_k), v_col, smoothstep(0.05, 0.9, h));
	// 다발의 아래쪽은 서로 가려서 어둡다
	float ao = mix(root_ao, 1.0, smoothstep(0.0, 0.8, h));
	ALBEDO = mix(col * ao, SNOW_COL * 0.9, snow_amount * (1.0 - smoothstep(0.10, 0.34, h)));
	ROUGHNESS = 0.85;
	SPECULAR = 0.08;
	BACKLIGHT = v_col * 0.3 * h;
	AO = ao;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_GRASS); }
}
