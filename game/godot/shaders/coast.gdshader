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
global uniform vec3 day_tint;

varying vec3 wp;
varying vec3 mesh_n; // 가까운 바위섬은 메시가 촘촘해서 점의 법선이 그림보다 자세하다

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	mesh_n = NORMAL;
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
	vec2 side = abs(n.x) > abs(n.z) ? vec2(wp.z, wp.y) : vec2(wp.x, wp.y);
	float slope = 1.0 - n.y;
	vec2 uv = mix(wp.xz, side, step(0.25, slope));
	vec4 k0 = texture(cliff_map, uv / 11.0 + 0.17);
	vec4 k1 = texture(cliff_map, uv / 34.0);
	vec4 k2 = texture(cliff_map, uv / 173.0 + 0.3);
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
	col = mix(wet, col, smoothstep(0.9, 2.1, line));
	float white = smoothstep(snow_line - 60.0, snow_line + 60.0, wp.y + (b - 0.5) * 260.0 + (grain - 0.5) * 160.0) * (1.0 - smoothstep(0.30, 0.52, slope));
	col = mix(col, snow, white);
	if (snow_amount > 0.001) { // 겨울: 물보라가 닿지 않는 높이부터 눕고 우묵한 곳에 눈이 앉고, 바람 맞는 등과 벼랑은 검게 남는다
		float lie = 1.0 - slope * 1.9 + (0.5 - grain) * 0.75 + (b - 0.5) * 0.45 + (0.5 - m.b) * 0.5 - low * crown * 0.10;
		float sw = snow_amount * smoothstep(0.38, 0.62, lie) * smoothstep(3.0, 6.5, line);
		col = mix(col * mix(1.0, 0.8, snow_amount), SNOW_COL, sw);
		white = max(white, sw);
	}
	n = normalize(n + vec3((k0.r - 0.5) * close + (k1.r - 0.5) * near + (k2.r - 0.5), 0.0, (k0.g - 0.5) * close + (k1.g - 0.5) * near + (k2.g - 0.5)) * 0.62 * (0.35 + 0.65 * bare) * (1.0 - 0.6 * white));
	float hz = sea_haze(wp, CAMERA_POSITION_WORLD);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ALBEDO = col * (1.0 - hz);
	AO = clamp(m.b * 1.25, 0.25, 1.0);
	AO_LIGHT_AFFECT = 0.35;
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	EMISSION = haze_rgb(wp, CAMERA_POSITION_WORLD, 1.0) * hz;
}
