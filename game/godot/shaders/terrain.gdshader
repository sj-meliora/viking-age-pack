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

uniform vec3 grass_a : source_color = vec3(0.15, 0.19, 0.06);
uniform vec3 grass_b : source_color = vec3(0.27, 0.29, 0.09);
uniform vec3 dry : source_color = vec3(0.42, 0.38, 0.17);
uniform vec3 dirt : source_color = vec3(0.30, 0.24, 0.17);
uniform vec3 rock : source_color = vec3(0.33, 0.33, 0.32);
uniform vec3 gravel : source_color = vec3(0.40, 0.39, 0.36);
uniform vec3 soil : source_color = vec3(0.16, 0.13, 0.10);
uniform vec3 forest_floor : source_color = vec3(0.17, 0.16, 0.09);
uniform vec3 moss_floor : source_color = vec3(0.10, 0.14, 0.05);
uniform vec3 grass_far : source_color = vec3(0.19, 0.25, 0.08); // 풀잎이 끝나는 거리에서 풀밭이 보이는 색
// 먼 산
uniform vec3 spruce : source_color = vec3(0.10, 0.16, 0.10);
uniform vec3 pine : source_color = vec3(0.15, 0.20, 0.11);
uniform vec3 birch_col : source_color = vec3(0.28, 0.34, 0.14);
uniform vec3 heath : source_color = vec3(0.36, 0.31, 0.20);
uniform vec3 heath_green : source_color = vec3(0.30, 0.33, 0.16);
uniform vec3 cliff : source_color = vec3(0.37, 0.37, 0.36);
uniform vec3 rust : source_color = vec3(0.36, 0.30, 0.24);
uniform vec3 lichen_col : source_color = vec3(0.50, 0.50, 0.45);
uniform vec3 snow_col : source_color = vec3(0.90, 0.92, 0.95);
// 먼 땅의 상세 지도: RG 기울기(x, z), B 둘레보다 높은 정도, A 나무가 덮은 정도. far_rect는 (x0, z0, 폭, 깊이)다.
uniform sampler2D far_map : repeat_disable, filter_linear_mipmap_anisotropic;
uniform vec4 far_rect = vec4(-2048.0, -2048.0, 4096.0, 4096.0);
// 폭포: 건너편 벽의 골(x = wf.x)을 따라 물까지 내리는 흰 물줄기. 땅의 겉면에 직접 그려서 늘 골에 붙어 흐른다.
// wf는 (골의 x, 아래 끝의 z, 위 끝의 z, 위 끝의 높이)다.
uniform vec4 wf = vec4(0.0, 0.0, 0.0, -1.0);
uniform float cloud_shadow_k = 0.5; // 구름의 그늘이 해의 빛을 가리는 정도 (흐린 날은 0)
uniform float tree_line = 600.0;
uniform float snow_line = 1150.0;

// 롱하우스의 마당 (world.gd의 yard_grass와 같은 자리): 처마 밑의 젖은 흙, 문 앞에서 나가는 길과 자갈
uniform vec4 house = vec4(0.0, 0.0, 1.0, 0.0); // 가운데의 x, z와 돌린 각의 cos, sin
uniform vec2 house_half = vec2(0.0);
uniform vec2 path_a; // 문 앞
uniform vec2 path_b;
uniform vec2 path_c;

#include "res://shaders/cloud_shadow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"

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

// 세 방향으로 읽어 법선으로 섞은 노이즈 (가파른 벽에서 무늬가 늘어나지 않는다)
float tri_r(sampler2D t, vec3 wp, vec3 n, float s, float o) {
	vec3 w = pow(abs(n), vec3(4.0));
	w /= (w.x + w.y + w.z);
	return texture(t, wp.zy * s + o).r * w.x + texture(t, wp.xz * s + o).r * w.y + texture(t, wp.xy * s + o).r * w.z;
}

void fragment() {
#ifdef REFLECT_PASS
	// 물에 비친 그림: 물 밑의 땅은 반사 카메라와 물의 면 사이에 있으므로 잘라낸다
	if (wpos.y < -0.05) discard;
#endif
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

	float cam_d = distance(CAMERA_POSITION_WORLD, wpos);
	vec3 g = mix(grass_a, grass_b, smoothstep(0.35, 0.75, n1));
	g = mix(g, dry, smoothstep(0.6, 0.9, n2 * 0.8 + n1 * 0.3) * 0.4);
	// 풀잎이 끝나는 거리(16~26 m) 밖에서는 땅이 풀밭 전체의 색을 맡는다: 풀잎의 끝과 뿌리가 섞인 빛으로 바꿔서,
	// 풀이 끝나는 자리에 밝은 띠가 지지 않게 한다
	g = mix(g, grass_far * (0.85 + 0.3 * n1), smoothstep(12.0, 30.0, cam_d) * 0.65);
	// 흙이 드러난 자리: 군데군데의 얼룩
	float bare = smoothstep(0.72, 0.82, n2 * 0.75 + n3 * 0.35) * 0.6;
	vec3 near_col = mix(g, dirt * (0.8 + 0.4 * n4), bare);
	// 숲의 바닥: 이끼와 떨어진 바늘잎, 어두운 블루베리 덤불이 얼룩진다. 나무는 world.gd가 심는다.
	float shrub = smoothstep(0.5, 0.7, texture(noise_b, p * 0.55 + 0.13).r * 0.7 + n2 * 0.4);
	vec3 ff = mix(moss_floor * (0.8 + 0.5 * n3), forest_floor * (0.75 + 0.5 * n4), smoothstep(0.45, 0.7, n1 * 0.6 + n3 * 0.5));
	ff = mix(ff, vec3(0.06, 0.09, 0.04), shrub * 0.7);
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

	// ---- 먼 산: pipeline/terrain/bake.py가 구운 상세 지도(far_map, 2 m/화소)의 굴곡과 숲으로 칠한다.
	// 지도 밖(2 km 너머)은 메시의 높이와 경사로 칠한다.
	float f1 = texture(noise_a, p * 0.0021).r;
	float h = wpos.y;
	vec2 fuv = (p - far_rect.xy) / far_rect.zw;
	vec2 fe = min(fuv, 1.0 - fuv) * far_rect.zw;
	float w_map = smoothstep(0.0, 200.0, min(fe.x, fe.y));
	vec4 fm = texture(far_map, clamp(fuv, 0.0, 1.0));
	vec2 fxz = fm.rg * 2.0 - 1.0;
	vec3 fn = normalize(mix(nw, vec3(fxz.x, sqrt(max(1.0 - dot(fxz, fxz), 0.0)), fxz.y), w_map));
	// 빙하가 깎은 벽은 45~65도라서, 위에서 내려다본 좌표로 노이즈를 읽으면 무늬가 세로로 늘어나 번져 보였다.
	// 벽의 결과 얼룩은 세 방향(동서를 보는 면, 땅, 남북을 보는 면)으로 읽어 법선으로 섞는다. (Claude가 정한 결정)
	float f2 = tri_r(noise_a, wpos, fn, 0.0093, 0.5);
	float f3 = tri_r(noise_b, wpos, fn, 0.041, 0.0);
	float fslope = 1.0 - fn.y;
	float cav = mix(0.0, (fm.b - 0.5) * 16.0, w_map); // 둘레보다 높으면(갈비뼈) +, 낮으면(골) - (m)
	float tl = tree_line + (f1 - 0.5) * 160.0;
	float cover_old = (1.0 - smoothstep(tl - 40.0, tl + 40.0, h)) * (1.0 - smoothstep(0.36, 0.48, slope + (f3 - 0.5) * 0.15));
	float cover = mix(cover_old, fm.a, w_map);

	// 숲: 가문비와 소나무의 짙은 갓 사이에 자작나무의 밝은 무리가 섞이고, 갓마다 해를 받는 쪽이 밝다
	float fcrown = texture(noise_b, p * 0.19).r;
	float fcrown2 = texture(noise_b, p * 0.083 + 0.31).r;
	float birch = smoothstep(0.6, 0.85, f2 * 0.6 + texture(noise_a, p * 0.031).r * 0.6);
	vec3 conifer = mix(spruce, pine, smoothstep(0.3, 0.8, f3));
	vec3 forest = mix(conifer, birch_col, birch * 0.6);
	// 갓 하나하나는 멀리서 한 점보다 작으므로, 밝고 어두운 차이를 작게 둔다(얼룩무늬로 보이지 않게)
	forest *= mix(0.78, 1.1, smoothstep(0.25, 0.8, fcrown * 0.7 + fcrown2 * 0.45));
	// 숲의 가장자리는 듬성하다: 나무 사이로 바닥(히스와 바위)이 비친다
	float thin = smoothstep(0.15, 0.6, cover) * mix(0.85, 1.0, smoothstep(0.35, 0.6, fcrown));
	// 숲의 나무(impostor.gdshader)가 서는 곳의 땅은 갓 사이로 보이는 숲 바닥이다: 갓의 그늘이라 어둡다
	forest *= mix(1.0, 0.68, w_map * smoothstep(0.3, 0.8, cover));

	// 바위 벽: 편마암의 잿빛에 녹물의 갈색 얼룩, 골에는 물이 흘러 젖은 검은 줄, 갈비뼈에는 밝은 지의류
	vec3 cl = cliff * (0.78 + 0.4 * f3) * mix(0.9, 1.08, f2);
	float strata = texture(noise_b, vec2(p.x * 0.004 + p.y * 0.002, h * 0.045)).r;
	cl *= 0.86 + 0.24 * strata;
	cl = mix(cl, rust, smoothstep(0.55, 0.8, tri_r(noise_a, wpos, fn, 0.017, 0.2)) * 0.45);
	float streak = texture(noise_b, vec2(p.x * 0.06 + p.y * 0.03, h * 0.0035)).r;
	float wetline = smoothstep(-0.5, -2.5, cav) * 0.7 + smoothstep(0.62, 0.8, streak) * 0.45;
	cl = mix(cl, cliff * 0.42, clamp(wetline, 0.0, 0.85));
	cl = mix(cl, lichen_col, smoothstep(0.6, 2.4, cav) * 0.55);
	// 덜 가파른 턱에는 풀과 히스가 앉는다
	vec3 ground_far = mix(heath * (0.8 + 0.4 * f3), heath_green * (0.85 + 0.3 * f2), smoothstep(0.4, 0.7, f2));
	ground_far = mix(ground_far, heath_green * 1.1, (1.0 - smoothstep(tl - 200.0, tl, h)) * 0.6);
	float gw = (1.0 - smoothstep(0.28, 0.46, fslope + (f3 - 0.5) * 0.1)) * 0.9;
	vec3 hi = mix(cl, ground_far, gw);
	vec3 far_col = mix(hi, forest, thin);
	// 물가의 띠: 젖은 바위와 자갈, 해초의 갈색
	float shore_band = 1.0 - smoothstep(0.6, 3.0 + f3 * 3.0, h);
	far_col = mix(far_col, mix(gravel * 0.5, vec3(0.20, 0.17, 0.10), smoothstep(0.4, 0.7, f3) * 0.6) * (0.8 + 0.4 * f3), shore_band);
	// 물 밑은 어두운 진흙
	far_col = mix(far_col, vec3(0.12, 0.11, 0.09), 1.0 - smoothstep(-2.0, 0.0, h));
	// 눈: 높고 덜 가파른 곳과, 높은 골짜기
	float sh = h + (f1 - 0.5) * 220.0 + (f3 - 0.5) * 60.0 - cav * 25.0;
	float sn = smoothstep(snow_line - 60.0, snow_line + 60.0, sh);
	sn *= 1.0 - smoothstep(0.42, 0.66, fslope - min(cav, 0.0) * 0.04);
	far_col = mix(far_col, snow_col * (0.86 + 0.14 * f3) * mix(0.82, 1.0, smoothstep(-2.0, 1.0, cav)), sn);
	// 골은 빛이 덜 든다
	far_col *= mix(1.0, clamp(0.8 + cav * 0.06, 0.62, 1.1), w_map * (1.0 - sn * 0.5));

	// 폭포: 세 갈래로 갈라졌다 모이는 물줄기가 아래로 흐르고, 바닥에서는 물보라로 퍼진다
	float wfall = 0.0;
	if (wf.w > 0.0 && abs(p.x - wf.x) < 40.0 && h < wf.w + 5.0 && h > -2.0 && p.y > wf.y - 30.0 && p.y < wf.z + 30.0) {
		float ht = clamp(h / wf.w, 0.0, 1.0); // 0은 물, 1은 위 끝
		float meander = (texture(noise_a, vec2(h * 0.006, 0.31)).r - 0.5) * 10.0;
		float wl = p.x - wf.x + meander;
		float width = mix(16.0, 5.0, sqrt(ht));
		float flow = texture(noise_b, vec2(wl * 0.09, h * 0.018 + TIME * 0.55)).r;
		float flow2 = texture(noise_b, vec2(wl * 0.23 + 0.4, h * 0.05 + TIME * 1.3)).r;
		// 갈래: 가운데와 양옆의 물줄기. 위에서는 가운데 하나, 내려오며 턱에 부딪혀 갈라진다.
		float split = smoothstep(0.85, 0.45, ht) * (0.5 + 0.5 * texture(noise_a, vec2(h * 0.011, 0.7)).r);
		float sw = width * 0.30;
		float d0 = abs(wl);
		float d1 = min(abs(wl - width * 0.55), abs(wl + width * 0.5));
		float strand = 1.0 - smoothstep(sw * 0.4, sw, d0);
		strand = max(strand, (1.0 - smoothstep(sw * 0.3, sw * 0.8, d1)) * split);
		float veil = (1.0 - smoothstep(width * 0.4, width, d0)) * 0.35; // 물줄기 둘레의 젖은 물안개
		float spray = (1.0 - smoothstep(0.0, 0.12, ht)) * (1.0 - smoothstep(width * 0.5, width * 1.6, d0));
		wfall = clamp(strand * smoothstep(0.25, 0.65, flow * 0.75 + flow2 * 0.45) + veil * flow + spray * (0.5 + 0.5 * flow2), 0.0, 1.0);
		wfall *= 1.0 - smoothstep(0.92, 1.0, ht); // 위 끝은 흐리게 시작한다
		// 물줄기 둘레의 바위는 젖어서 어둡고 나무가 없다
		float wetz = 1.0 - smoothstep(width * 0.6, width * 1.8, d0);
		far_col = mix(far_col, cliff * 0.5, wetz * 0.3 * (1.0 - sn) * (1.0 - wfall));
		far_col = mix(far_col, vec3(0.86, 0.89, 0.90), wfall);
	}

	// 구름의 그늘: 해를 가리는 구름이 산을 지나간다. 가까운 곳(주인공 둘레)에는 넣지 않는다.
	float cshade = cloud_shadow(wpos) * smoothstep(90.0, 220.0, cam_d);
	far_col *= 1.0 - cshade * cloud_shadow_k;

	vec3 col = mix(far_col, near_col, w_near);
	ALBEDO = col;
	float near_rough = mix(mix(mix(0.96, 0.85, max(rk, sp.g)), 0.78, yard), 0.7, wet * sp.r);
	ROUGHNESS = mix(mix(mix(0.95, 0.72, sn), 0.4, wfall), near_rough, w_near);
	// 폭포의 흰 물은 그늘에서도 조금 밝다 (물보라가 하늘빛을 흩뿌린다)
	EMISSION = vec3(0.10, 0.11, 0.12) * wfall * (1.0 - w_near);
	// 먼 곳은 상세 지도의 기울기로 빛을 받는다(메시는 멀수록 성기다)
	vec3 nfar = normalize(mix(nw, fn, 1.0 - w_near));
	NORMAL = normalize((VIEW_MATRIX * vec4(nfar, 0.0)).xyz);
	NORMAL_MAP = texture(detail_normal, p * 0.9).rgb;
	NORMAL_MAP_DEPTH = mix(0.25, mix(0.7, 1.4, max(max(bare, rk), max(grav, sp.r))), w_near);
	if (review_mask > 0.5) {
		int cn = RM_GROUND;
		if (max(rk, sp.g * (1.0 - 0.65 * sp.a * smoothstep(25.0, 60.0, cam_d))) > 0.5) cn = RM_NEAR_ROCK;
		else if (sp.r > 0.5 && grav < 0.5) cn = RM_GRAVEL;
		int cf = RM_HEATH;
		if (wfall > 0.4) cf = RM_WATERFALL;
		else if (sn > 0.5) cf = RM_SNOW;
		else if (shore_band > 0.5) cf = RM_SHORE;
		else if (thin > 0.5) cf = RM_FAR_FOREST;
		else if (gw < 0.45) cf = RM_CLIFF;
		ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0;
		EMISSION = rm_color(w_near > 0.5 ? cn : cf);
	}
}
