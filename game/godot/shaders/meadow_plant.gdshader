// 여름 풀밭의 식물 (#31, Claude가 정한 결정): scripts/meadow.gd가 심는 판. 그림은 tools/make_meadow.py가 그린다.
// band 0: 가까운 포기(한 칸 0.42 x 0.84 m), band 1: 먼 풀밭의 낮은 띠(그림 6.4 x 0.8 m의 한 토막).
// INSTANCE_CUSTOM: r 무작위 값, g 포기의 칸 또는 띠의 줄, b 그림의 자리, a 높이의 배율. 기저의 x.y와 z.y는 땅의 기울기다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_disabled;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
#include "res://shaders/meadow.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;
global uniform float fsr_bias;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D tex : source_color, repeat_enable, filter_linear_mipmap;
uniform float band = 0.0;
uniform vec3 cell = vec3(0.42, 0.84, 0.5); // 가까운 포기의 판의 폭과 높이 (m), 그림에서 칸이 시작하는 세로 자리
uniform float wide = 1.9;      // 띠의 폭 (m)
uniform float near_gain = 0.95;
uniform float bloom_gain = 1.0; // 꽃잎의 밝기의 몫
uniform float band_gain = 0.84;
uniform float root_k = 0.55;   // 띠의 밑동이 땅의 색에 녹는 몫
uniform float cut = 0.42;
uniform float low_far = 0.72;  // 20 m 밖에서 포기의 높이의 몫

varying vec2 v_q;    // 띠 안의 자리: x는 가운데에서 끝까지 -1~1, y는 위에서 아래로 0~1
varying vec3 v_tint; // 풀빛에 곱하는 자리마다의 빛깔
varying flat float v_row;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec2 to = root.xz - CAMERA_POSITION_WORLD.xz;
	float d = length(to);
	float rnd = INSTANCE_CUSTOM.r;
	vec3 right = normalize(vec3(-to.y, 0.0, to.x));
	right.y = dot(right.xz, vec2(MODEL_MATRIX[0].y, MODEL_MATRIX[2].y));
	float side = UV.x - 0.5;
	float up = 1.0 - UV.y;
	float grow;
	vec3 p;
	float blow = gust_wave(noise_a, root.xz);
	float sway = blow + breeze(noise_a, root.xz);
	if (band < 0.5) {
		// 멀어지며 한 포기씩 땅으로 줄어든다. 카메라에 바짝 붙은 포기는 화면을 가려서 세우지 않는다
		grow = (1.0 - smoothstep(22.0 + 6.0 * rnd, 28.0 + 6.0 * rnd, d)) * smoothstep(0.7, 1.3, d);
		float s = INSTANCE_CUSTOM.a;
		p = root + right * side * cell.x * s * (INSTANCE_CUSTOM.b < 0.5 ? -1.0 : 1.0);
		// 멀어지면 풀잎이 낮아지므로 꽃과 이삭도 함께 낮춘다: 그대로 두면 울타리 앞의 허공에 떠 보인다
		p.y += up * cell.y * s * grow * mix(1.0, low_far, smoothstep(9.0, 20.0, d));
		float bend = sway * 2.2 + sin(TIME * 1.7 + rnd * 6.28 + dot(root.xz, vec2(0.35, 0.22))) * 0.22;
		p.xz += WIND_DIR * bend * wind_strength * 0.085 * up * up;
		vec2 away = root.xz - hero_pos.xz; // 주인공이 지나가면 바깥으로 눕는다
		float push = 1.0 - smoothstep(0.15, 0.62, length(away));
		p.xz += normalize(away + vec2(1e-4)) * push * 0.24 * up;
		p.y -= push * 0.20 * up;
		UV = vec2((floor(INSTANCE_CUSTOM.g * 8.0) + UV.x) / 8.0, cell.z + UV.y * (1.0 - cell.z));
	} else {
		// 풀잎이 옅어지는 자리에서 자라 나오고, 멀수록 성기게 선다 (겹쳐 그리는 화소가 늘지 않게)
		grow = smoothstep(13.0 + 3.0 * rnd, 19.0 + 3.0 * rnd, d) * (1.0 - smoothstep(48.0, 62.0, d)) * smoothstep(0.0, 0.12, 28.0 / d - rnd);
		p = root + right * side * wide;
		p.y += up * 0.52 * INSTANCE_CUSTOM.a * grow - 0.04;
		p.xz += WIND_DIR * sway * wind_strength * 0.14 * up;
		UV.x = UV.x * wide / 6.4 + INSTANCE_CUSTOM.b;
	}
	VERTEX = grow < 0.01 ? root : p;
	v_q = vec2(side * 2.0, 1.0 - up);
	v_row = INSTANCE_CUSTOM.g;
	NORMAL = vec3(0.0, 1.0, 0.0);
	const vec3 mean = vec3(0.150, 0.160, 0.045); // 그림의 풀빛의 평균 (선형)
	v_tint = meadow_tint(noise_a, root.xz, mean) / mean * mix(0.88, 1.12, rnd) * (1.0 + 0.60 * blow * wind_strength);
}

void fragment() {
	vec2 uv = UV;
	if (band > 0.5) {
		// 띠의 양 끝으로 갈수록 풀이 낮아져서, 판의 모서리가 보이지 않는다. 한 뼘마다 들쭉날쭉하게 낮춘다: 고르게 낮추면 둥근 비늘로 보인다
		float n = fract(sin(floor(UV.x * 80.0) * 12.9898 + v_row * 7.0) * 43758.5453);
		float y = v_q.y * 0.78 + 0.22 - 0.74 * smoothstep(0.45, 1.05, abs(v_q.x) + n * 0.40) - 0.10 * n;
		if (y < 0.02) discard;
		uv.y = (y * 0.984 + 0.008 + (v_row > 0.5 ? 1.0 : 0.0)) * 0.25;
	}
	vec4 t = texture(tex, uv, fsr_bias);
	if (t.a < cut) discard;
	// 풀빛만 자리의 빛깔을 따른다. 흰 꽃과 보라 꽃, 노란 꽃, 수영의 붉은 이삭은 제 빛깔을 지킨다
	float bloom = max(smoothstep(0.55, 0.85, t.b / max(t.g, 1e-3)), smoothstep(1.35, 1.65, t.r / max(t.g, 1e-3)));
	bloom = max(bloom, smoothstep(0.42, 0.56, t.g)); // 앵초의 옅은 노랑
	vec3 c = t.rgb * mix(v_tint, vec3(bloom_gain), bloom) * (band > 0.5 ? band_gain : near_gain);
	c *= mix(1.0, 0.62, (band > 0.5 ? root_k : 0.7) * smoothstep(0.55, 1.0, v_q.y)); // 밑동은 서로 가려 어둡다
	ALBEDO = c;
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ROUGHNESS = 1.0;
	SPECULAR = 0.08;
	BACKLIGHT = c * 0.3;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); BACKLIGHT = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
