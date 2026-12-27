// 밭의 포기: 엇갈린 판 두 장에 줄기와 이삭의 그림(crops.png)을 붙인다. 바람에 밭 전체가 물결치고, 주인공이 지나가면 옆으로
// 눕는다. INSTANCE_CUSTOM.r은 포기마다의 무작위 값, .g는 그림의 칸(보리 둘, 귀리 둘)이다. (#19)
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_disabled;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;
global uniform float fsr_bias;
uniform sampler2D tex : source_color, repeat_disable, filter_linear_mipmap;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform float fade_start = 17.0;
uniform float fade_end = 25.0;
uniform float gain = 0.82;
uniform vec3 night_tone = vec3(1.0); // 밤에 어둡게 하는 정도 (world.gd의 _night_lift, #41)

varying float v_h;
varying float v_k;
varying float v_d;
varying flat float v_r; // 포기마다의 무작위 값. 섞이지 않게 flat으로 넘긴다

// 정수 둘로 0~1의 값을 뽑는다. 정수만 받으므로 장마다 값이 달라지지 않는다
float pick(vec2 n) {
	vec3 q = fract(n.xyx * 0.1031);
	q += dot(q, q.yzx + 33.33);
	return fract((q.x + q.y) * q.z);
}

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = 1.0 - UV.y;
	v_h = h;
	float rnd = INSTANCE_CUSTOM.r;
	v_r = rnd;
	UV.x = clamp(UV.x, 0.01, 0.99) * 0.25 + floor(INSTANCE_CUSTOM.g * 4.0) * 0.25;
	float d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	v_d = d;
	// 멀어지면 윗면(crop_field) 속으로 내려간다
	float sink = smoothstep(fade_start, fade_end, d);
	vec3 p = VERTEX;
	p.y = root.y + (p.y - root.y) * (1.0 - 0.45 * sink);
	// 바람: 밭을 건너가는 물결(윗면의 셰이더와 같은 식)과 포기마다의 떨림
	float t = TIME;
	float blow = gust_wave(noise_a, root.xz);
	float wave = blow + breeze(noise_a, root.xz);
	// 거둔 밭의 그루터기는 한 뼘이 안 되는 뻣뻣한 밑동이라 바람에 눕지도 밝아지지도 않는다. 흔들리게 두었더니 사용자가
	// "밑동밖에 안남은 풀들이 움직이는게 뭔가 부자연스러웠어"라고 했다 (#33)
	float standing = 1.0 - clamp(snow_amount + autumn_amount, 0.0, 1.0);
	float bend = standing * (0.25 + wave * 2.6 + (0.18 + 0.25 * blow) * sin(t * 2.3 + rnd * 6.28 + dot(root.xz, vec2(0.5, 0.3)))) * wind_strength;
	float hh = h * h;
	p.xz += vec2(0.872, 0.490) * bend * 0.10 * hh;
	p.y -= bend * 0.022 * hh;
	vec2 away = root.xz - hero_pos.xz;
	float push = 1.0 - smoothstep(0.22, 0.80, length(away));
	p.xz += normalize(away + vec2(1e-4)) * push * 0.42 * hh;
	p.y -= push * 0.30 * hh;
	VERTEX = p;
	float big = texture(noise_a, root.xz * 0.017 + 0.3).r;
	v_k = mix(0.84, 1.12, rnd) * mix(0.90, 1.10, smoothstep(0.3, 0.7, big)) * (1.0 + 0.22 * blow * standing);
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.75));
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	// 겨울: 거둔 밭의 그루터기. 낫으로 벤 높이(12~18 cm) 위는 그리지 않는다 (#33)
	// 줄기마다 벤 높이를 달리한다. 포기마다 하나의 높이로 자르면 빗살처럼 가지런했다
	if (snow_amount + autumn_amount > 0.5) {
		// 전에는 바람에 따라 바뀌는 밝기(v_k)를 큰 수에 곱해 뽑아서, 바람이 불면 밑동의 높이와 자리가 장마다 새로 뽑혔다.
		// 사용자가 "밑동밖에 안남은 풀들이 움직이는게 뭔가 부자연스러웠어"라고 한 것이 이것이다 (#33)
		float stalk = pick(vec2(floor(UV.x * 88.0), floor(v_r * 1021.0)));
		if (v_h > 0.075 + 0.05 * fract(v_r * 37.0) + 0.075 * stalk || stalk < 0.18 || fract(v_r * 91.7) < 0.35 * snow_amount) discard; // 셋 가운데 하나는 눈에 다 묻힌다
	}
	vec4 c = texture(tex, UV, fsr_bias);
	// 멀리서는 줄기가 화소보다 가늘어서 밉맵의 알파가 옅어진다. 자르는 값을 낮춰 성기지 않게 한다
	if (c.a < mix(0.42, 0.14, smoothstep(3.0, 16.0, v_d))) discard;
	float ao = max(mix(0.35, 1.0, smoothstep(0.1, 0.8, v_h)), snow_amount);
	ALBEDO = c.rgb * v_k * gain * night_tone;
	// 그루터기는 바랜 짚빛이고 밑동은 눈에 묻힌다. 그림의 밑동은 잎의 그늘이라 거의 검어서 그대로 쓰지 않는다
	if (snow_amount > 0.5) ALBEDO = mix(vec3(0.36, 0.31, 0.225) * v_k, SNOW_COL * 0.9, 1.0 - smoothstep(0.02, 0.07, v_h));
	if (autumn_amount > 0.5) ALBEDO = vec3(0.335, 0.240, 0.112) * v_k * mix(0.55, 1.0, smoothstep(0.0, 0.12, v_h)) * night_tone;
	AO = ao;
	ROUGHNESS = 1.0;
	SPECULAR = 0.08; // 기본값이면 비껴 본 먼 밭에 하늘빛이 얹혀 모래밭처럼 허옇게 보인다 (#19)
	BACKLIGHT = c.rgb * 0.35 * v_h;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
