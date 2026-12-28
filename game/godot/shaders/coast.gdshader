// 원해에서 보이는 뭍과 섬 (#75, #76, Claude가 정한 결정): 메시는 먼 산에서 성기므로 땅의 기울기와 우묵한 정도를 그림에서 읽는다.
// 물가의 검은 바위, 낮은 평지의 풀과 히스, 비탈의 바위, 높은 곳의 눈. 공기는 집 맵의 먼 땅과 같은 식이다.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_disabled;
#include "haze.gdshaderinc"
#include "season.gdshaderinc"
#include "snow.gdshaderinc"

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform sampler2D cliff_map : repeat_enable, filter_linear_mipmap_anisotropic; // RG: 굴곡, B: 틈의 그늘, A: 밝기
uniform sampler2D land_map : repeat_disable, filter_linear_mipmap_anisotropic; // RG: 기울기, B: 우묵한 정도
uniform vec4 land_rect = vec4(0.0, 0.0, 1.0, 1.0);
uniform vec3 grass : source_color = vec3(0.27, 0.31, 0.15);
uniform vec3 heath : source_color = vec3(0.33, 0.29, 0.19);
uniform vec3 rock : source_color = vec3(0.37, 0.37, 0.36);
uniform vec3 rust : source_color = vec3(0.36, 0.30, 0.24);
uniform vec3 wet : source_color = vec3(0.12, 0.12, 0.115);
uniform vec3 snow : source_color = vec3(0.90, 0.92, 0.95);
uniform float snow_line = 700.0;
uniform float relief = 1.0; // 먼 산의 우묵한 곳을 어둡게 하는 정도
uniform float deep = 0.65;  // 먼 산의 바위와 풀의 밝기
uniform float air = 0.7;    // 먼 산을 덮는 공기에 곱하는 값
uniform float moonlit = 1.0; // 밤에 섬의 밝기에 곱하는 값 (sea.gd). 노출을 올린 밤에는 섬이 바다보다 훨씬 밝아서, 여름의 바위까지 눈이 온 것처럼 희게 떴다
uniform vec4 swell = vec4(0.0); // 가장 긴 너울 (sea.gd의 wave[0]): 파수 x, z, 위상, 진폭
global uniform vec3 day_tint;

varying vec3 wp;
varying vec3 mesh_n; // 가까운 바위섬은 메시가 촘촘해서 점의 법선이 그림보다 자세하다

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	mesh_n = NORMAL;
}

vec4 plate(float k, float off, vec3 w, vec3 gx, vec3 gy) {
	vec4 c = vec4(0.0);
	if (w.x > 0.03) c += textureGrad(cliff_map, wp.zy * k + off, gx.zy * k, gy.zy * k) * w.x;
	if (w.y > 0.03) c += textureGrad(cliff_map, wp.xz * k + off, gx.xz * k, gy.xz * k) * w.y;
	if (w.z > 0.03) c += textureGrad(cliff_map, wp.xy * k + off, gx.xy * k, gy.xy * k) * w.z;
	return c / (w.x * step(0.03, w.x) + w.y * step(0.03, w.y) + w.z * step(0.03, w.z));
}

void fragment() {
	vec4 m = texture(land_map, (wp.xz - land_rect.xy) * land_rect.zw);
	vec2 nh = m.rg * 2.0 - 1.0;
	vec3 n = normalize(vec3(nh.x, sqrt(max(1.0 - dot(nh, nh), 0.02)), nh.y));
	float dist = distance(wp, CAMERA_POSITION_WORLD);
	n = normalize(mix(normalize(mesh_n), n, smoothstep(700.0, 1600.0, dist)));
	float a = texture(noise_a, wp.xz * 0.0013).r;
	float b = texture(noise_b, wp.xz * 0.0061 + wp.y * 0.0021).r;
	float c = texture(noise_b, wp.xz * 0.047).r;
	// 바위의 판과 틈: 비탈이 서 있는 쪽으로 붙인다
	float slope = 1.0 - n.y;
	// 세 쪽에서 붙인 그림을 섞는다. 한 쪽만 고르면 쪽이 바뀌는 자리에 V자의 이음매가 보인다
	vec3 tw = abs(n) * vec3(1.0, 0.75, 1.0);
	tw *= tw;
	tw *= tw;
	tw /= tw.x + tw.y + tw.z;
	vec3 gx = dFdx(wp), gy = dFdy(wp);
	vec4 k0 = plate(1.0 / 11.0, 0.17, tw, gx, gy);
	vec4 k1 = plate(1.0 / 34.0, 0.0, tw, gx, gy);
	vec4 k2 = plate(1.0 / 173.0, 0.3, tw, gx, gy);
	float near = 1.0 - smoothstep(250.0, 1400.0, dist);
	float close = 1.0 - smoothstep(60.0, 260.0, dist);
	float grain = mix(mix(k2.b, k1.b, near * 0.6), k0.b, close * 0.4);
	float bare = smoothstep(0.10, 0.30, slope + (b - 0.5) * 0.22 + (0.5 - grain) * 0.12);
	// 바닷바람을 맞는 낮은 섬은 맨 바위가 등마다 드러나고, 흙과 풀은 우묵한 곳에만 남는다
	float low = 1.0 - smoothstep(14.0, 60.0, wp.y);
	float crown = smoothstep(0.50, 0.30, slope * -2.6 + 0.42 + (c - 0.5) * 0.9 + (b - 0.5) * 0.9 + (0.5 - grain) * 0.8 + wp.y * 0.006);
	bare = max(bare, low * crown);
	bare = max(bare, smoothstep(330.0, 620.0, wp.y + (a - 0.5) * 320.0) * 0.85);
	vec3 soil = mix(grass, heath, smoothstep(0.38, 0.66, a * 0.55 + b * 0.45)) * mix(0.74, 1.20, c * 0.5 + b * 0.5);
	soil = season_green(soil, a, 0.8);
	vec3 stone = mix(rock, rust, smoothstep(0.52, 0.80, b) * 0.6) * mix(0.62, 1.22, grain);
	vec3 col = mix(soil, stone, bare);
	// 파도가 닿는 바위는 젖어 검고, 그 위의 띠는 풀이 없는 맨 바위다
	float line = wp.y + (b - 0.5) * 2.2 + (c - 0.5) * 1.2;
	col = mix(stone * 1.05, col, smoothstep(2.6, 5.4, line));
	vec3 soaked = mix(wet, stone * 0.55, 0.45) * mix(0.75, 1.25, grain); // 검은 이끼가 앉은 젖은 바위
	soaked = mix(vec3(0.066, 0.059, 0.043), soaked, smoothstep(0.25, 0.95, line)); // 물낯 바로 위의 갈색 해초
	col = mix(soaked, col, smoothstep(0.9, 2.3, line));
	float white = smoothstep(snow_line - 60.0, snow_line + 60.0, wp.y + (b - 0.5) * 260.0 + (grain - 0.5) * 160.0) * (1.0 - smoothstep(0.30, 0.52, slope));
	col = mix(col, snow, white);
	if (snow_amount > 0.001) { // 겨울: 물보라가 닿지 않는 높이부터 눕고 우묵한 곳에 눈이 앉고, 바람 맞는 등과 벼랑은 검게 남는다
		float lie = 1.0 - slope * 1.9 + (0.5 - grain) * 0.75 + (b - 0.5) * 0.45 + (0.5 - m.b) * 0.5 - low * crown * 0.10;
		float sw = snow_amount * smoothstep(0.38, 0.62, lie) * smoothstep(3.0, 6.5, line);
		col = mix(col * mix(1.0, 0.8, snow_amount), SNOW_COL, sw);
		white = max(white, sw);
	}
	n = normalize(n + vec3((k0.r - 0.5) * close + (k1.r - 0.5) * near + (k2.r - 0.5), 0.0, (k0.g - 0.5) * close + (k1.g - 0.5) * near + (k2.g - 0.5)) * 0.62 * (0.35 + 0.65 * bare) * (1.0 - 0.6 * white));
	// 물마루가 핥고 지나간 자리의 흰 거품. 물의 셰이더와 같은 너울을 따라 오르내린다
	if (wp.y < 2.2 && dist < 900.0) {
		float up = swell.w * sin(dot(swell.xy, wp.xz) + swell.z);
		float top = up * 1.1 + 0.16 + (c - 0.5) * 0.35 + (texture(noise_b, wp.xz * 0.21).r - 0.5) * 0.5;
		float low_k = smoothstep(top, top - 0.42, wp.y);
		float froth = texture(noise_b, wp.xz * 0.83).r; // 흘러내리는 거품의 결. 문턱으로 끊으면 바위에 앉은 눈처럼 보인다
		col = mix(col, vec3(0.58, 0.62, 0.64), low_k * mix(0.35, 0.95, smoothstep(0.30, 0.68, froth + low_k * 0.18)) * (1.0 - smoothstep(500.0, 900.0, dist)));
	}
	col *= mix(1.0, mix(0.45, 1.12, smoothstep(0.30, 0.95, m.b)), relief * smoothstep(900.0, 2500.0, dist));
	col *= mix(1.0, deep, smoothstep(900.0, 2500.0, dist) * (1.0 - white));
	col *= mix(moonlit, 1.0, 0.5 * smoothstep(900.0, 2500.0, dist) * (1.0 - white)); // 먼 산의 바위는 이미 deep으로 어두워서 절반만 낮춘다
	float hz = 1.0 - pow(1.0 - sea_haze(wp, CAMERA_POSITION_WORLD), air);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ALBEDO = col * (1.0 - hz);
	AO = clamp(m.b * 1.25, 0.25, 1.0);
	AO_LIGHT_AFFECT = 0.35;
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	EMISSION = haze_rgb(wp, CAMERA_POSITION_WORLD, 1.0) * hz;
}
