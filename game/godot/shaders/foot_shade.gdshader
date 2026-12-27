// 사람과 짐승의 발밑 그늘 (scripts/foot_shade.gd, Claude가 정한 결정): 몸과 신발이 하늘을 가려서 땅에 닿는 빛이 줄어드는 몫이다.
// 엔진은 해의 그림자만 만들고 이 그늘은 만들지 않아서, 해가 약한 흐린 날과 밤에는 사람이 땅에 오려 붙인 것처럼 보였다.
// 화면 전체에서 구석의 그늘을 찾는 효과(SSAO)는 폰에서 7 ms가 들어 껐으므로(#26), 발밑에 얇은 판 하나를 깔고 식으로 셈한다.
shader_type spatial;
render_mode blend_mix, unshaded, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

#include "res://shaders/review_mask.gdshaderinc"

uniform float h[25];          // 판의 꼭짓점 5x5의 높이 (판의 가운데에서 잰 값, m)
uniform vec4 body_seg;        // 몸의 양 끝 (판 위의 x, z 둘). 사람은 두 끝이 거의 같고, 짐승은 등을 따라 길다
uniform vec2 body = vec2(0.18, 0.42); // 몸의 반지름(m), 바로 밑에서 하늘을 가리는 몫
uniform vec4 foot_a;          // 왼발의 뒤꿈치와 앞꿈치 (판 위의 x, z 둘)
uniform vec4 foot_b;          // 오른발
uniform vec2 press = vec2(0.0); // 두 발이 땅에 붙은 정도 (0은 들림)
uniform float strength = 0.8; // 땅이 받는 빛 가운데 하늘빛의 몫

varying vec2 v_p;

const float R_END = 0.95;      // 판의 반폭 (foot_shade.gd의 HALF와 같다)
const float NUDGE = 0.04;     // 판을 카메라 쪽으로 당기는 거리(m). 화면의 자리는 그대로이고, 울퉁불퉁한 땅에 파묻히지 않는다

void vertex() {
	v_p = VERTEX.xz;
	VERTEX.y = h[VERTEX_ID];
	vec4 v = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	v.xyz *= 1.0 - NUDGE / max(length(v.xyz), 0.5);
	POSITION = PROJECTION_MATRIX * v;
}

float seg_dist(vec2 p, vec4 s) {
	vec2 a = p - s.xy;
	vec2 b = s.zw - s.xy;
	return length(a - b * clamp(dot(a, b) / max(dot(b, b), 1e-5), 0.0, 1.0));
}

// 높이 10 cm의 신발 옆에서 하늘이 가려지는 몫: 밑창 바로 옆은 절반이고 20 cm 밖에서 거의 없어진다
float shoe(float d0) {
	float d = max(d0 - 0.040, 0.0);
	return 0.62 * (1.0 - d / sqrt(d * d + 0.010));
}

void fragment() {
	float q = seg_dist(v_p, body_seg) / body.x;
	float a = body.y / (1.0 + q * q * 0.40);
	vec2 d = vec2(seg_dist(v_p, foot_a), seg_dist(v_p, foot_b));
	a = 1.0 - (1.0 - a) * (1.0 - shoe(d.x) * press.x) * (1.0 - shoe(d.y) * press.y);
	// 디딘 발의 바로 밑은 보이지 않는 땅이라 비운다. 그대로 두면 카메라 쪽으로 당긴 판이 신발의 밑단을 띠처럼 어둡게 덮는다
	vec2 under = press * (1.0 - smoothstep(vec2(0.026), vec2(0.058), d));
	a *= (1.0 - under.x) * (1.0 - under.y);
	vec2 e = abs(v_p) / R_END;
	a *= 1.0 - smoothstep(0.55, 1.0, length(e));
	ALBEDO = vec3(0.010, 0.011, 0.014);
	ALPHA = review_mask > 0.5 ? 0.0 : a * strength;
}
