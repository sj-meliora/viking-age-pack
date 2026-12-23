// 개울의 물: 이끼 낀 자갈 바닥 위를 얕게 흐르는 갈색 물. UV는 (가로 -1~1, 흐른 거리 m), COLOR.r은 흐르는 비탈, .g는 어귀에서
// 0으로 옅어지는 값이다. 하늘을 비스듬한 각도에서만 비추고, 비탈진 자리에서는 물거품이 인다. (#19, Claude가 정한 결정)
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
global uniform float fsr_bias;
global uniform vec3 hero_pos;
global uniform float hero_wake;   // 물속을 걷는 정도 (0~1, main.gd)
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap;
uniform vec3 body : source_color = vec3(0.150, 0.135, 0.095);
uniform vec3 foam_col : source_color = vec3(0.74, 0.76, 0.74);
uniform vec3 sky_col = vec3(0.4, 0.5, 0.6);
uniform vec3 bank_col = vec3(0.055, 0.075, 0.040); // 둑의 풀과 숲이 비친 빛 (선형)

varying vec3 v_w;

void vertex() {
	v_w = VERTEX;
}

void fragment() {
	float u = UV.x;
	float s = UV.y;
	float grade = COLOR.r;
	float sp = 0.45 + 2.2 * grade; // 흐르는 빠르기 (m/s)
	// 두 겹의 물결을 서로 다른 빠르기로 흘린다. 돌에 갈라진 물결이라 흐르는 쪽으로 길다
	vec2 q = vec2(u * 1.7, s);
	vec3 n1 = texture(detail_normal, q * vec2(0.45, 0.20) - vec2(0.0, TIME * sp * 0.20), fsr_bias).xyz * 2.0 - 1.0;
	vec3 n2 = texture(detail_normal, q * vec2(0.75, 0.38) + vec2(0.37, -TIME * sp * 0.27), fsr_bias).xyz * 2.0 - 1.0;
	vec2 nxy = (n1.xy + n2.xy) * (0.22 + 0.5 * smoothstep(0.03, 0.2, grade));
	float dist = length(VERTEX);
	nxy *= 1.0 - 0.7 * smoothstep(8.0, 40.0, dist);
	vec3 side = normalize((VIEW_MATRIX * vec4(TANGENT, 0.0)).xyz);
	NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(nxy.x, 0.0, nxy.y, 0.0)).xyz);
	float cosv = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	float fr = 0.03 + 0.97 * pow(1.0 - cosv, 5.0);
	// 물거품: 비탈진 자리와 돌 뒤에서 줄지어 흘러내린다
	float f1 = texture(noise_b, vec2(u * 0.55, s * 0.16 - TIME * sp * 0.16)).r;
	float f2 = texture(noise_b, vec2(u * 0.90 + 0.4, s * 0.31 - TIME * sp * 0.22)).r;
	float foam = smoothstep(0.62, 0.86, f1 * 0.6 + f2 * 0.5 + smoothstep(0.04, 0.30, grade) * 0.30 - 0.06);
	foam *= smoothstep(0.035, 0.10, grade) * 0.62;
	float edge = 1.0 - smoothstep(0.62, 1.0, abs(u) + (f2 - 0.5) * 0.35);
	// 개울을 걷는 주인공의 발 둘레: 물결이 고리로 퍼지고 거품이 인다 (바다의 water.gdshader와 같은 방식)
	float hd = length(v_w.xz - hero_pos.xz);
	float ring = 0.0;
	if (hd < 2.5 && hero_pos.y < v_w.y + 0.03) {
		// 거품은 잘게 부서진 옅은 얼룩으로만 둔다. 고르게 채우면 발밑에 흰 천을 깐 것처럼 보였다
		float bits = texture(noise_b, v_w.xz * 3.1 + vec2(0.0, TIME * 0.35)).r * 0.55 + texture(noise_b, v_w.xz * 7.3 - vec2(TIME * 0.5, 0.0)).r * 0.45;
		// 고리는 물살과 돌에 일그러져서 고르지 않고, 두어 걸음 안에서 사라진다
		ring = sin((hd + (f1 - 0.5) * 0.30 + (bits - 0.5) * 0.22) * 15.0 - TIME * 7.0) * exp(-hd * 2.6) * smoothstep(0.06, 0.25, hd) * hero_wake;
		foam = max(foam, (1.0 - smoothstep(0.10, 0.42, hd)) * smoothstep(0.50, 0.70, bits) * 0.42 * hero_wake);
	}
	vec3 stones = body * (0.55 + 0.9 * texture(noise_b, v_w.xz * 1.1).r);
	ALBEDO = mix(stones * (1.0 + 0.5 * min(ring, 0.0)), foam_col, foam);
	// 비스듬히 본 개울은 하늘이 아니라 건너편 둑의 풀과 숲을 비춘다. 하늘만 비추게 했을 때는 멀리서 하늘색 띠를 깐 것처럼 보였다 (#29)
	vec3 rw = (INV_VIEW_MATRIX * vec4(reflect(-VIEW, NORMAL), 0.0)).xyz;
	vec3 seen = mix(bank_col, sky_col, smoothstep(0.18, 0.62, rw.y));
	EMISSION = seen * fr * (1.0 - foam) * 0.9 + vec3(dot(sky_col, vec3(0.3, 0.5, 0.2))) * max(ring, 0.0) * 0.17;
	ROUGHNESS = mix(0.12, 0.7, foam);
	SPECULAR = 0.0;
	ALPHA = edge * COLOR.g * mix(0.70, 0.95, max(foam, fr));
	// 겨울: 둑에서부터 얼음과 눈이 덮고, 물살이 센 가운데만 열려 있다 (#33)
	if (snow_amount > 0.001) {
		float ib = texture(noise_b, v_w.xz * 0.42).r;
		float ice = snow_amount * smoothstep(0.40, 0.56, abs(u) + (ib - 0.5) * 0.7 - grade * 0.6);
		ALBEDO = mix(ALBEDO, SNOW_COL * mix(0.72, 1.0, smoothstep(0.5, 0.8, abs(u))), ice);
		EMISSION *= 1.0 - 0.85 * ice;
		ROUGHNESS = mix(ROUGHNESS, 0.7, ice);
		ALPHA = max(ALPHA, ice * edge * COLOR.g);
	}
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_WATER); ALPHA = step(0.5, edge); }
}
