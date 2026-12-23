// 엔진의 기본 재질을 쓰는 물체(집, 창고, 우물, 선착장)의 눈: 겨울에만 material_overlay로 겹쳐 그린다. 여름에는 붙이지 않으므로
// 그리는 양이 늘지 않는다. 위를 보는 면에만 앉고, 처마 밑과 벽에는 바람에 날린 얇은 눈만 군데군데 붙는다. (#33, Claude가 정한 결정)
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, shadows_disabled, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform float lo = 0.30; // 이보다 누운 면부터 눈이 앉는다
uniform float hi = 0.52;

// 집 안: 벽의 안쪽과 지붕의 밑면보다 아래에는 눈이 없다. x_row·z_row는 세계의 자리를 집의 자리로 옮기는 행,
// box는 (용마루에 수직인 반폭, 나란한 반길이, 벽 위의 높이, 지붕의 기울기)
uniform int rooms = 0;
uniform vec4 room_x[4];
uniform vec4 room_z[4];
uniform vec4 room_box[4];

varying vec3 v_w;
varying vec3 v_n;

void vertex() {
	v_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	for (int i = 0; i < rooms; i++) {
		float rx = abs(dot(room_x[i], vec4(v_w, 1.0)));
		float rz = abs(dot(room_z[i], vec4(v_w, 1.0)));
		vec4 b = room_box[i];
		if (rx < b.x + 0.05 && rz < b.y + 0.05 && v_w.y < b.z + (b.x - rx) * b.w - 0.02) discard;
	}
	vec3 n = normalize(v_n);
	vec2 q = v_w.xz + vec2(0.0, v_w.y * 0.6);
	float a = texture(noise_a, q * 0.16).r;
	float b = texture(noise_b, q * 0.75).r;
	float nz = a * 0.5 + b * 0.5;
	float s = snow_on(n.y, nz, lo, hi);
	// 밟고 다니는 널(선착장, 다리, 문턱)의 눈은 다져지고 군데군데 벗겨진다. 지붕과 보처럼 높은 곳은 고르게 덮인다
	float tread = smoothstep(0.90, 0.97, n.y) * (1.0 - smoothstep(2.6, 3.4, v_w.y));
	// 얼룩이 잘고 가장자리가 또렷하면 표범 무늬를 칠한 것처럼 보였다. 바람에 몰린 큰 자리로 넓고 부드럽게 남긴다
	float drift = texture(noise_a, q * 0.11 + 0.3).r * 0.62 + texture(noise_b, q * 0.24).r * 0.38;
	s *= mix(1.0, smoothstep(0.36, 0.60, drift + (b - 0.5) * 0.10), tread);
	s *= smoothstep(0.10, 0.30, v_w.y); // 물에 잠기는 말뚝과 배의 밑에는 앉지 않는다
	if (s < 0.01) discard;
	ALBEDO = SNOW_COL * (0.90 + 0.14 * a);
	// 눈의 굴곡: 노이즈의 기울기로 완만한 둔덕을 준다
	float e = 0.12;
	float hx = texture(noise_b, q * 0.75 + vec2(e * 0.75, 0.0)).r - b;
	float hz = texture(noise_b, q * 0.75 + vec2(0.0, e * 0.75)).r - b;
	vec3 wn = normalize(n + vec3(-hx, 0.0, -hz) * 1.4);
	NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	ROUGHNESS = SNOW_ROUGH;
	SPECULAR = SNOW_SPEC;
	ALPHA = clamp(s * 1.15, 0.0, 1.0);
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ALPHA = 0.0; }
}
