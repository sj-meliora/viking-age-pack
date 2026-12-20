// 땅: 가까운 곳(걸을 수 있는 범위와 그 둘레)은 풀밭 위에 pipeline/terrain/bake.py가 구운 층(자갈, 바위, 흙, 숲의
// 바닥)을 칠하고, 먼 산은 높이와 경사로 칠한다(물가의 젖은 바위, 숲, 벼랑, 높은 곳의 히스, 눈).
// 두 칠은 가까운 격자의 가장자리 10 m에서 섞여서, 가까운 메시와 먼 메시의 이음매에서도 색이 같다.
// 색은 세계 좌표에서 잡아서 이음매가 없다.
shader_type spatial;
render_mode diffuse_burley;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
// 가까운 곳의 층: R 자갈, G 바위, B 흙(개울 바닥), A 숲의 바닥. splat_rect는 (x0, z0, 폭, 깊이)다.
uniform sampler2D splat : repeat_disable, filter_linear;
uniform vec4 splat_rect = vec4(-72.0, -70.0, 144.0, 120.0);

uniform vec3 grass_a : source_color = vec3(0.21, 0.22, 0.06);
uniform vec3 grass_b : source_color = vec3(0.32, 0.31, 0.09);
uniform vec3 dry : source_color = vec3(0.42, 0.38, 0.17);
uniform vec3 dirt : source_color = vec3(0.30, 0.24, 0.17);
uniform vec3 rock : source_color = vec3(0.33, 0.33, 0.32);
uniform vec3 gravel : source_color = vec3(0.40, 0.39, 0.36);
uniform vec3 soil : source_color = vec3(0.16, 0.13, 0.10);
uniform vec3 forest_floor : source_color = vec3(0.17, 0.16, 0.09);
// 먼 산
uniform vec3 forest_a : source_color = vec3(0.13, 0.18, 0.12);
uniform vec3 forest_b : source_color = vec3(0.20, 0.24, 0.13);
uniform vec3 heath : source_color = vec3(0.30, 0.28, 0.19);
uniform vec3 cliff : source_color = vec3(0.26, 0.27, 0.27);
uniform vec3 snow_col : source_color = vec3(0.90, 0.92, 0.95);
uniform float tree_line = 560.0;
uniform float snow_line = 780.0;

// 롱하우스의 마당 (world.gd의 yard_grass와 같은 자리): 처마 밑의 젖은 흙, 문 앞에서 나가는 길과 자갈
uniform vec4 house = vec4(0.0, 0.0, 1.0, 0.0); // 가운데의 x, z와 돌린 각의 cos, sin
uniform vec2 house_half = vec2(0.0);
uniform vec2 path_a; // 문 앞
uniform vec2 path_b;
uniform vec2 path_c;

varying vec3 wpos;
varying vec3 wnorm;

float seg_dist(vec2 p, vec2 a, vec2 b) {
	vec2 ab = b - a;
	float t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
	return length(a + ab * t - p);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 p = wpos.xz;
	vec3 nw = normalize(wnorm);
	float slope = 1.0 - nw.y;
	float n1 = texture(noise_a, p * 0.013).r;
	float n2 = texture(noise_a, p * 0.071 + 0.37).r;
	float n3 = texture(noise_b, p * 0.43).r;
	float n4 = texture(noise_b, p * 2.1).r;

	// ---- 가까운 곳: 풀밭과 구운 층
	vec2 suv = (p - splat_rect.xy) / splat_rect.zw;
	vec2 edge = min(suv, 1.0 - suv) * splat_rect.zw; // 가장자리까지의 거리(m)
	float w_near = smoothstep(0.0, 10.0, min(edge.x, edge.y));
	vec4 sp = texture(splat, clamp(suv, 0.0, 1.0));

	vec3 g = mix(grass_a, grass_b, smoothstep(0.35, 0.75, n1));
	g = mix(g, dry, smoothstep(0.6, 0.9, n2 * 0.8 + n1 * 0.3) * 0.4);
	// 흙이 드러난 자리: 군데군데의 얼룩
	float bare = smoothstep(0.72, 0.82, n2 * 0.75 + n3 * 0.35) * 0.6;
	vec3 near_col = mix(g, dirt * (0.8 + 0.4 * n4), bare);
	// 숲의 바닥: 이끼와 떨어진 잎. 멀리서는(카메라에서 25~60 m) 바닥이 아니라 나무의 지붕이 보이므로, 나무 갓의
	// 얼룩(4 m쯤)이 진 어두운 숲의 색으로 바꾼다. 나무는 #17에서 심는다.
	float cam_d = distance(CAMERA_POSITION_WORLD, wpos);
	float crown = texture(noise_b, p * 0.23).r * 0.6 + texture(noise_b, p * 0.071 + 0.4).r * 0.5;
	vec3 canopy = mix(forest_a, forest_b, smoothstep(0.4, 0.8, crown)) * mix(0.6, 1.15, smoothstep(0.35, 0.75, crown));
	vec3 ff = mix(forest_floor * (0.75 + 0.5 * n3), canopy, smoothstep(25.0, 60.0, cam_d));
	near_col = mix(near_col, ff, sp.a);
	// 흙(개울 바닥)
	near_col = mix(near_col, soil * (0.7 + 0.6 * n4), sp.b);
	// 자갈: 잿빛 돌이 박힌 해변. 물가는 젖어서 어둡다.
	float pebble = smoothstep(0.45, 0.7, texture(noise_b, p * 3.1).r);
	vec3 grav_col = gravel * (0.62 + 0.55 * pebble) * (0.85 + 0.3 * n3);
	float wet = 1.0 - smoothstep(0.05, 0.45 + n3 * 0.2, wpos.y);
	grav_col *= mix(1.0, 0.62, wet);
	near_col = mix(near_col, grav_col, sp.r);
	// 바위: 갈라진 틈은 어둡고, 위를 향한 면에는 잿빛 지의류와 이끼가 앉는다
	float crack = 1.0 - smoothstep(0.0, 0.05, abs(texture(noise_b, p * 0.19).r - 0.5));
	crack = max(crack, 1.0 - smoothstep(0.0, 0.035, abs(texture(noise_b, p * 0.47 + 0.3).r - 0.5)) * 0.7);
	vec3 rk_col = rock * (0.6 + 0.6 * n3) * (1.0 - 0.45 * crack);
	float lichen = smoothstep(0.55, 0.75, n2 * 0.6 + n3 * 0.5) * smoothstep(0.75, 0.92, nw.y);
	rk_col = mix(rk_col, vec3(0.36, 0.38, 0.32) * (0.85 + 0.3 * n4), lichen * 0.5);
	float moss = smoothstep(0.6, 0.8, n1 * 0.5 + n3 * 0.6) * smoothstep(0.85, 0.97, nw.y);
	rk_col = mix(rk_col, grass_a * 1.1, moss * 0.7);
	// 숲 비탈에 드러난 바위는 멀리서 보면 나무 갓에 반쯤 가려진다
	near_col = mix(near_col, rk_col, sp.g * (1.0 - 0.65 * sp.a * smoothstep(25.0, 60.0, cam_d)));

	// 마당: 벽 둘레는 처마에서 떨어지는 물에 젖은 검은 흙이고, 문 앞과 길은 밟혀서 흙과 자갈이 드러난다
	float yard = 0.0;
	float grav = 0.0;
	if (house_half.x > 0.1) {
		vec2 d0 = p - house.xy;
		vec2 l = vec2(d0.x * house.z - d0.y * house.w, d0.x * house.w + d0.y * house.z);
		float dh = length(max(abs(l) - house_half, 0.0));
		float wetw = 1.0 - smoothstep(0.5, 1.5 + n3 * 0.9, dh);
		float pd = min(seg_dist(p, path_a, path_b), seg_dist(p, path_b, path_c));
		float lane = 1.0 - smoothstep(0.35, 0.9 + n3 * 0.5, pd);
		float door = 1.0 - smoothstep(1.3, 2.8 + n2, length(p - path_a));
		yard = max(wetw, max(lane, door) * 0.92);
		float pb = smoothstep(0.52, 0.68, texture(noise_b, p * 3.1).r) * smoothstep(0.3, 0.6, texture(noise_b, p * 0.5 + 0.2).r);
		grav = max(lane, door) * pb;
		near_col = mix(near_col, soil * (0.7 + 0.6 * n4), yard);
		near_col = mix(near_col, gravel * (0.75 + 0.5 * n4), grav * 0.85);
	}
	// 가파른 곳은 바위가 드러난다
	float rk = smoothstep(0.24, 0.42, slope + (n3 - 0.5) * 0.12);
	near_col = mix(near_col, rock * (0.75 + 0.5 * n3), rk);
	near_col *= 0.82 + 0.36 * n4;

	// ---- 먼 산: 높이와 경사로 칠한다
	float f1 = texture(noise_a, p * 0.0021).r;
	float f2 = texture(noise_a, p * 0.0093 + 0.5).r;
	float f3 = texture(noise_b, p * 0.041).r;
	float h = wpos.y;
	vec3 forest = mix(forest_a, forest_b, smoothstep(0.3, 0.75, f2 * 0.7 + f3 * 0.4));
	forest *= mix(0.7, 1.12, smoothstep(0.3, 0.7, texture(noise_b, p * 0.09).r));
	// 나무가 자라는 곳: 나무 한계선보다 낮고, 벼랑(50~58도보다 가파른 곳)이 아닌 곳
	float tl = tree_line + (f1 - 0.5) * 160.0;
	float trees = (1.0 - smoothstep(tl - 40.0, tl + 40.0, h)) * (1.0 - smoothstep(0.36, 0.48, slope + (f3 - 0.5) * 0.15));
	vec3 cl = cliff * (0.7 + 0.5 * f3) * mix(0.85, 1.1, f2);
	// 벼랑의 세로 줄: 물이 흘러내린 자국
	cl *= 0.85 + 0.25 * texture(noise_b, vec2(p.x * 0.05, h * 0.004) + p.y * 0.01).r;
	vec3 hi = mix(cl, heath * (0.8 + 0.4 * f3), (1.0 - smoothstep(0.32, 0.5, slope)) * 0.85);
	vec3 far_col = mix(hi, forest, trees);
	// 물가의 띠: 젖은 바위와 자갈
	float shore_band = 1.0 - smoothstep(1.0, 4.0 + f3 * 3.0, h);
	far_col = mix(far_col, gravel * 0.55 * (0.8 + 0.4 * f3), shore_band);
	// 물 밑은 어두운 진흙
	far_col = mix(far_col, vec3(0.12, 0.11, 0.09), 1.0 - smoothstep(-2.0, 0.0, h));
	// 눈: 높고 덜 가파른 곳
	float sn = smoothstep(snow_line - 60.0, snow_line + 60.0, h + (f1 - 0.5) * 220.0 + (f3 - 0.5) * 60.0);
	sn *= 1.0 - smoothstep(0.38, 0.62, slope);
	far_col = mix(far_col, snow_col * (0.92 + 0.08 * f3), sn);

	vec3 col = mix(far_col, near_col, w_near);
	ALBEDO = col;
	float near_rough = mix(mix(mix(0.96, 0.85, max(rk, sp.g)), 0.78, yard), 0.7, wet * sp.r);
	ROUGHNESS = mix(mix(0.95, 0.7, sn), near_rough, w_near);
	NORMAL_MAP = texture(detail_normal, p * 0.9).rgb;
	NORMAL_MAP_DEPTH = mix(0.4, mix(0.7, 1.4, max(max(bare, rk), max(grav, sp.r))), w_near);
}
