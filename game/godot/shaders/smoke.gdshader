// 롱하우스의 연기 구멍에서 오르는 연기 (#32). 카메라를 보는 부드러운 덩이 여럿을 한 번에 그린다. 덩이마다 나이가 있고, 나이가 들수록
// 바람을 타고 옆으로 흐르고, 커지고, 옅어진다. 자리는 모두 여기서 TIME으로 셈해서 CPU가 할 일이 없다. (Claude가 정한 결정)
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform vec3 smoke_col = vec3(0.36, 0.43, 0.47);  // 날씨마다 world.gd가 넣는다 (선형)
uniform vec3 fire = vec3(0.0);  // 밤에 연기 구멍의 불빛이 연기의 밑동을 비춘다 (#39)
uniform float amount = 0.34;   // 덩이 하나의 짙기
uniform float k = 1.0;         // 크기와 오르는 높이의 배율. 훈제막의 틈에서 새는 연기는 작다 (#21)
uniform float life = 11.0;     // 피어서 사라질 때까지 (초)
uniform vec2 wind = vec2(1.05, 0.35); // 바람 (m/s, 동쪽과 남쪽)
#include "res://shaders/review_mask.gdshaderinc"
varying float v_a;
varying vec2 v_n;
varying flat float v_seed;
varying float v_fire;

void vertex() {
	float seed = INSTANCE_CUSTOM.y;
	float n = TIME / life + INSTANCE_CUSTOM.x;
	float age = fract(n);
	float turn = floor(n) * 0.37 + seed;       // 한 바퀴 돌 때마다 다른 모양
	float s = age * life;
	// 구멍을 나설 때는 곧게 오르다가 식으면서 눕는다
	float rise = k * 2.9 * (1.0 - exp(-s * 0.42)) + 0.10 * s;
	float gust = 1.0 + 0.22 * sin(TIME * 0.23) + 0.12 * sin(TIME * 0.61 + 1.7);
	vec2 drift = wind * gust * (s - 1.6 * (1.0 - exp(-s / 1.6)));
	// 소용돌이: 나이가 들수록 크게 흔들린다. 같은 때 핀 덩이는 같이 움직여서 한 줄기로 보인다
	float born = TIME - s;
	vec3 swirl = vec3(sin(born * 1.10 + s * 0.35), 0.55 * sin(born * 1.63 + s * 0.50 + 2.0), cos(born * 0.87 + s * 0.30)) * 0.11 * s
		+ (fract(vec3(turn * 7.13, turn * 3.77, turn * 5.31)) - 0.5) * 0.13 * s;
	vec3 c = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz + vec3(drift.x, rise, drift.y) + swirl;
	float size = k * (0.26 + 0.27 * s);
	float a = 6.2832 * fract(turn * 2.71) + (fract(turn * 9.1) - 0.5) * 0.35 * s;
	vec2 q = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * VERTEX.xy * size;
	vec3 right = INV_VIEW_MATRIX[0].xyz, up = INV_VIEW_MATRIX[1].xyz;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(c + right * q.x + up * q.y, 1.0);
	VERTEX = (VIEW_MATRIX * vec4(c + right * q.x + up * q.y, 1.0)).xyz;
	v_n = VERTEX.xy * 0.0 + UV * 2.0 - 1.0;
	v_seed = turn;
	v_fire = exp(-max(rise + drift.x * 0.4, 0.0) * 0.85);
	v_a = smoothstep(0.0, 0.05, age) * pow(1.0 - age, 1.6);
}

void fragment() {
	float r = length(v_n);
	vec2 uv = v_n * 0.16 + fract(vec2(v_seed * 1.37, v_seed * 2.11));
	float n = texture(noise_a, uv).r * 0.65 + texture(noise_a, uv * 2.3 + 0.4).r * 0.35;
	// 가장자리를 노이즈로 파먹어서 동그란 덩이가 드러나지 않게 한다
	float d = smoothstep(1.0, 0.15, r + (n - 0.5) * 1.1);
	ALBEDO = smoke_col * (0.86 + 0.28 * n) + fire * v_fire * (0.7 + 0.6 * n);
	ALPHA = clamp(d * v_a * amount, 0.0, 1.0);
	if (review_mask > 0.5) ALPHA = 0.0;
}
