shader_type spatial;
// 화덕의 불꽃: 세워 둔 판에 노이즈로 흔들리는 불꽃의 모양을 그린다. 빛을 받지 않고 더해서 그린다.
// (Claude가 정한 결정, game/README.md)
render_mode blend_add, unshaded, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform float strength = 0.9;
uniform float gain = 1.0; // 집 안의 노출을 낮춘 만큼 밝힌다 (world.gd의 _apply_hall_light)

void fragment() {
	if (review_mask > 0.5) discard;
	float h = 1.0 - UV.y; // 0: 아래, 1: 위
	float t = TIME;
	float n1 = texture(noise_b, vec2(UV.x * 0.55 + 0.13, UV.y * 0.45 + t * 0.55)).r;
	float n2 = texture(noise_b, vec2(UV.x * 1.30 + 0.71, UV.y * 1.10 + t * 1.15)).r;
	float x = (UV.x - 0.5) * 2.0 + (n1 - 0.5) * 0.9 * h;
	// 아래는 넓고 위로 갈수록 좁아지는 혀 모양. 끝은 노이즈로 끊어진다.
	float width = mix(0.78, 0.04, pow(h, 0.85));
	float body = 1.0 - smoothstep(width * 0.45, width, abs(x));
	float top = 1.0 - smoothstep(0.30 + n2 * 0.55, 0.92, h + (n1 - 0.5) * 0.2);
	float base = smoothstep(0.0, 0.10, h);
	float a = body * top * base;
	vec3 hot = vec3(1.0, 0.70, 0.30);
	vec3 mid = vec3(1.0, 0.45, 0.10);
	vec3 cool = vec3(0.75, 0.16, 0.03);
	float k = clamp(h * 1.25 + (n2 - 0.5) * 0.35, 0.0, 1.0);
	vec3 col = k < 0.5 ? mix(hot, mid, k * 2.0) : mix(mid, cool, (k - 0.5) * 2.0);
	ALBEDO = col * strength * gain;
	ALPHA = clamp(a * (1.15 - 0.5 * k), 0.0, 1.0);
}
