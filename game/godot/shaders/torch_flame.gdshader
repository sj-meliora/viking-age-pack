shader_type spatial;
// 횃불의 불꽃 (#39, scripts/dusk_lights.gd): 늘 카메라를 보고 서는 판 하나에 화덕의 불꽃(flame.gdshader)과 같은 모양을 그린다
render_mode blend_add, unshaded, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
#include "res://shaders/review_mask.gdshaderinc"
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform float seed = 0.0;
uniform float gain = 0.75;

void vertex() {
	vec3 c = MODEL_MATRIX[3].xyz;
	vec3 to = CAMERA_POSITION_WORLD - c;
	vec3 r = normalize(cross(vec3(0.0, 1.0, 0.0), vec3(to.x, 0.0, to.z) + vec3(1e-4, 0.0, 0.0)));
	vec3 wp = c + r * VERTEX.x + vec3(0.0, VERTEX.y, 0.0);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wp, 1.0)).xyz;
}

void fragment() {
	if (review_mask > 0.5) discard;
	float h = 1.0 - UV.y;
	float t = TIME + seed * 37.0;
	float n1 = texture(noise_b, vec2(UV.x * 0.50 + seed, UV.y * 0.40 + t * 0.62)).r;
	float n2 = texture(noise_b, vec2(UV.x * 1.20 + seed * 3.1, UV.y * 1.00 + t * 1.25)).r;
	float x = (UV.x - 0.5) * 2.0 + (n1 - 0.5) * 1.1 * h;
	// 아래는 머리를 감싸고, 배가 부르다가 위로 갈수록 뾰족하다
	float w = mix(0.40, 0.62, smoothstep(0.0, 0.25, h)) * pow(max(1.0 - h, 0.0), 0.75);
	float body = 1.0 - smoothstep(w * 0.40, w + 0.02, abs(x));
	float top = 1.0 - smoothstep(0.42 + n2 * 0.50, 0.96, h);
	float a = body * top * smoothstep(0.0, 0.06, h);
	float k = clamp(h * 1.1 + abs(x) * 0.55 + (n2 - 0.5) * 0.35, 0.0, 1.0);
	vec3 col = k < 0.5 ? mix(vec3(1.0, 0.78, 0.42), vec3(1.0, 0.47, 0.12), k * 2.0) : mix(vec3(1.0, 0.47, 0.12), vec3(0.70, 0.15, 0.03), k * 2.0 - 1.0);
	ALBEDO = col * gain;
	ALPHA = clamp(a * (1.1 - 0.45 * k), 0.0, 1.0);
}
