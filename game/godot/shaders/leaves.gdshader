// 가까운 나무의 잎(pipeline/vegetation의 잎 카드). 엔진의 기본 재질로는 아래를 향한 잎 뭉치가 하늘의 어두운 아래쪽만 비춰서
// 흐린 날에도 거의 검었고, 뭉치마다 위는 밝은 연두색, 아래는 검은색으로 갈려 브로콜리처럼 보였다 (#28, Claude가 정한 결정)
shader_type spatial;
render_mode cull_back, diffuse_lambert_wrap, specular_schlick_ggx;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float tone = 1.0;
uniform vec4 moon_front = vec4(0.0); // 달빛을 정면으로 받는 잎을 밝히는 정도. 먼 숲(impostor.gdshader)과 같다 (#41)
uniform float lift = 0.6;     // 노멀을 하늘 쪽으로 세우는 정도: 잎은 기운 판이 겹친 것이라, 아래쪽 뭉치도 옆과 위에서 드는 빛을 받는다
uniform float through = 0.55; // 해를 등진 잎이 통과시키는 빛
uniform float shade_k = 1.0;  // 꼭짓점 색에 든 수관 속의 그늘을 쓰는 정도
uniform float vary = 0.2;     // 뭉치마다의 빛깔과 밝기의 차이
uniform float cut = 0.6;      // 잎 그림을 자르는 문턱: 높일수록 잎 사이의 틈이 벌어진다
uniform vec3 tint = vec3(1.0);  // 종마다의 빛깔: 가문비나무는 구운 색이 거의 검어서 밝힌다
uniform float sway = 1.0;     // 바람에 흔들리는 정도
uniform float crumb = 0.4;    // 멀리서 잎 뭉치의 그림을 잘게 부수는 정도. 0.8이면 서 있을 때 잎의 깜박임이 더 는다 (시험용: --leaf=crumb:0,crumb_low:0,fleck:0이면 전의 잎)
uniform float crumb_low = 0.02; // 그때 문턱을 낮추는 몫. 높이면 갓이 두꺼워진다
uniform float fleck = 0.8;    // 잎 한 장만 한 칸마다 밝기를 달리하는 정도
uniform float fleck_px = 26.0; // 그 칸의 크기 (그림의 텍셀)

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform float deciduous = 0.0; // 1이면 겨울에 잎이 지고, 카드의 그림이 잔가지(winter_tex)로 바뀐다 (자작나무)
uniform sampler2D winter_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
global uniform float fsr_bias;
global uniform float wind_strength;

varying vec3 v_wp;
varying float v_ny;
varying float v_front;
varying float v_tree; // 나무마다의 무작위 값 (0~1)
varying float v_gust; // 지나가는 바람의 세기 (wind_wave, 풀밭과 같은 띠)

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wp = wp;
	v_front = 1.0 + moon_front.w * smoothstep(-0.1, 0.8, dot(normalize(CAMERA_POSITION_WORLD - MODEL_MATRIX[3].xyz), moon_front.xyz));
	v_tree = fract(sin(dot(MODEL_MATRIX[3].xz, vec2(12.9898, 78.233))) * 43758.5453);
	// 바람: 가지가 느리게 오가고 잎이 잘게 떤다. 줄기(껍질)는 움직이지 않으므로 줄기에서 먼 잎일수록 크게 움직인다.
	// 풀밭을 지나가는 바람의 띠가 닿으면 잎이 바람 쪽으로 밀리고 떨림이 커진다. 나무 한 그루가 한꺼번에 기울지 않게 잎의 자리에서 읽는다 (#32)
	v_gust = wind_wave(noise_a, wp.xz);
	float reach = clamp(length(VERTEX.xz) / 2.5, 0.0, 1.0);
	float ph = dot(wp, vec3(0.55, 0.35, 0.45));
	float slow = sin(TIME * 1.1 + ph * 0.35) * 0.6 + sin(TIME * 1.9 + ph * 0.8) * 0.4;
	float fine = sin(TIME * 5.3 + ph * 4.1) * 0.5 + sin(TIME * 7.1 + ph * 6.3) * 0.5;
	vec3 off = vec3(0.8, 0.0, 0.45) * (slow * 0.045 * reach + v_gust * 0.20 * reach + fine * mix(0.007, 0.018, v_gust)) + vec3(0.0, 1.0, 0.0) * (slow * 0.02 * reach + v_gust * 0.03 * reach + fine * mix(0.005, 0.012, v_gust));
	VERTEX += (inverse(MODEL_MATRIX) * vec4(off * wind_strength * sway, 0.0)).xyz;
	v_ny = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz).y;
	NORMAL = normalize(NORMAL + vec3(0.0, lift, 0.0));
}

void fragment() {
	bool bare = deciduous * snow_amount > 0.5;
	vec4 c = bare ? texture(winter_tex, UV, fsr_bias) : texture(color_tex, UV, fsr_bias);
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = cut;
	if (bare) {
		// 잔가지는 멀리서 화소보다 가늘어져 밉맵의 알파가 옅어진다. 한 문턱으로 자르면 가지가 사라지거나 잎 같은 덩어리로 뭉친다.
		// 그림의 칸(밉맵의 텍셀)마다 문턱을 달리해서, 옅은 만큼 성기게 남긴다. 칸은 카드에 붙어 있어서 카메라가 움직여도 끓지 않는다
		vec2 fw = max(fwidth(UV) * 1024.0, vec2(1.0));
		float lv = floor(log2(max(fw.x, fw.y)) + 0.5);
		vec2 tx = floor(UV * 1024.0 / exp2(lv));
		float hs = fract(sin(dot(tx, vec2(12.9898, 78.233))) * 43758.5453);
		ALPHA_SCISSOR_THRESHOLD = mix(0.40, 0.06 + 0.62 * hs, smoothstep(0.5, 2.0, lv));
	}
	// 멀어지면 밉맵이 잎과 잎 사이의 틈과 잎마다의 밝기를 섞어서, 뭉치 하나가 매끈한 덩어리로 잘린다. 겨울의 잔가지처럼 카드에 붙은 칸마다
	// 문턱을 달리해서 틈을 되살리고, 잎 한 장만 한 칸마다 밝기를 달리해서 겹친 잎으로 보이게 한다 (#28)
	float leaf_l = 1.0;
	if (!bare) {
		vec2 sz = vec2(textureSize(color_tex, 0));
		vec2 fw = max(fwidth(UV) * sz, vec2(1.0));
		float lm = log2(max(fw.x, fw.y));
		float lv = floor(lm + 0.5);
		vec2 tx = floor(UV * sz / exp2(lv));
		float hs = fract(sin(dot(tx, vec2(12.9898, 78.233))) * 43758.5453);
		ALPHA_SCISSOR_THRESHOLD = mix(cut, clamp(cut - crumb_low + crumb * (hs - 0.5), 0.08, 0.97), smoothstep(0.5, 2.0, lv) * step(0.001, crumb));
		vec2 cell = UV * sz / fleck_px;
		cell.x += 0.5 * mod(floor(cell.y), 2.0); // 벽돌처럼 엇갈려서 바둑판으로 보이지 않게 한다
		float hl = fract(sin(dot(floor(cell), vec2(39.346, 11.135))) * 24634.6345);
		leaf_l = 1.0 + fleck * (hl - 0.5) * smoothstep(1.0, 2.5, lm) * smoothstep(fleck_px, fleck_px * 0.4, exp2(lm)); // 칸이 화소보다 작아지면 끈다
	}
	vec3 col = c.rgb * tint * leaf_l * mix(vec3(1.0), COLOR.rgb, shade_k);
	// 뭉치마다 빛깔이 조금씩 다르다: 어떤 가지는 누렇고 어떤 가지는 푸르다
	float n = sin(v_wp.x * 1.7 + v_wp.y * 1.1) * sin(v_wp.y * 1.9 - v_wp.z * 1.3) * 0.5 + sin(v_wp.x * 0.6 - v_wp.z * 0.8 + v_wp.y * 0.5) * 0.5;
	col *= 1.0 + n * vary;
	col = mix(col, col * vec3(1.18, 1.0, 0.72), clamp(n, 0.0, 1.0) * vary * 2.0);
	if (bare) col = c.rgb * mix(vec3(1.0), COLOR.rgb, shade_k * 0.5);
	else if (deciduous > 0.5) col = season_birch(col, clamp(v_tree + n * 0.35, 0.0, 1.0)); // 나무마다 물든 정도가 다르다
	if (!bare) col *= 1.0 + 0.22 * deciduous * max(v_gust - 0.16, 0.0) * wind_strength; // 뒤집힌 잎의 옅은 뒷면이 보인다
	ALBEDO = col * tone * v_front;
	NORMAL_MAP = texture(normal_tex, UV, fsr_bias).rgb;
	// 겨울: 위를 보는 가지마다 눈이 얹히고, 밑과 속은 짙은 바늘잎이 남는다 (#33)
	if (snow_amount > 0.001 && !bare) {
		float sk = snow_on(v_ny + (NORMAL_MAP.g - 0.5) * 0.9, 0.5 + n * 0.5, 0.18, 0.62) * smoothstep(0.35, 0.75, COLOR.g);
		ALBEDO = mix(ALBEDO, SNOW_COL * 0.95, sk * 0.9);
	}
	ROUGHNESS = 0.85;
	SPECULAR = 0.0; // 낮은 해를 마주 보면 겉면 반사(0.2)가 잎의 색보다 밝아져 크림색 꽃처럼 떴다 (독립 평가)
	BACKLIGHT = bare ? vec3(0.0) : col * vec3(1.05, 1.0, 0.6) * through;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_OTHER); }
}
