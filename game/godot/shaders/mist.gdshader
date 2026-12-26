// 폭포의 물보라: 바닥에서 피어오르는 흰 안개. 카메라를 향하는 판에 부드러운 얼룩을 그린다.
// 폭포의 발치에는 늘 안개가 서려 있고, 거기서 떨어져 나온 덩이가 바람에 밀려 옆으로 흐르며 퍼지다가 사라진다. (#32, Claude가 정한 결정)
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_lambert, specular_disabled, unshaded;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
global uniform vec3 day_tint; // 늦은 오후에 견준 하늘빛 (#37)
uniform vec3 mist_col : source_color = vec3(0.86, 0.89, 0.92);
uniform float strength = 0.34;

uniform float centre_y = 20.0; // 판의 가운데의 높이(m). world.gd의 _waterfall과 같다
varying vec2 q; // 폭포의 발치에서 잰 자리(m): x는 바람이 부는 쪽(+x), y는 높이

void vertex() {
	// 카메라를 향하되 세로는 세운 채로 둔다
	vec3 up = vec3(0.0, 1.0, 0.0);
	vec3 to_cam = normalize(vec3(INV_VIEW_MATRIX[3].x, 0.0, INV_VIEW_MATRIX[3].z) - vec3(MODEL_MATRIX[3].x, 0.0, MODEL_MATRIX[3].z));
	vec3 right = normalize(cross(up, to_cam));
	vec3 wp = MODEL_MATRIX[3].xyz + right * VERTEX.x + up * VERTEX.y;
	q = vec2(VERTEX.x * right.x, VERTEX.y + centre_y);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(wp, 1.0);
}

float puff(vec2 at, float r, vec2 squash) {
	float d = length((q - at) * squash) / r;
	float s = 1.0 - smoothstep(0.1, 1.0, d);
	return s * s;
}

void fragment() {
	if (review_mask > 0.5) discard;
	// 발치의 안개
	float n = textureLod(noise_b, q * vec2(0.0062, -0.0065) + vec2(0.0, TIME * 0.018), 3.0).r * 0.65
		+ textureLod(noise_b, q * vec2(0.0136, -0.0152) + vec2(-TIME * 0.008, TIME * 0.036), 2.5).r * 0.45;
	float a = puff(vec2(0.0, 5.0), 30.0, vec2(1.0, 1.25)) * smoothstep(0.25, 0.85, n);
	// 바람에 밀려 가는 덩이 넷: 저마다의 나이에 따라 옆으로 가고, 떠오르고, 커지고, 옅어진다
	for (int i = 0; i < 4; i++) {
		float k = float(i);
		float age = fract(TIME / 19.0 + k * 0.25);
		float seed = floor(TIME / 19.0 + k * 0.25) * 0.37 + k * 0.61;
		vec2 at = vec2(2.0 + 46.0 * age * (0.8 + 0.4 * fract(seed * 3.7)), 6.0 + 17.0 * pow(age, 0.8) * (0.7 + 0.6 * fract(seed * 5.3)));
		float w = smoothstep(0.0, 0.18, age) * pow(1.0 - age, 1.5);
		float pn = textureLod(noise_b, (q - at) * 0.011 / (0.7 + 0.8 * age) + vec2(fract(seed), fract(seed * 1.9)), 2.5).r;
		a = max(a, a * 0.6 + puff(at, 13.0 + 17.0 * age, vec2(0.9, 1.3)) * w * smoothstep(0.28, 0.75, pn) * 0.9);
	}
	ALBEDO = mist_col * day_tint;
	ALPHA = clamp(a * strength, 0.0, 1.0) * smoothstep(60.0, 48.0, abs(q.x)) * smoothstep(-6.0, 0.0, q.y);
}
