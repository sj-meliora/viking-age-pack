// 산허리에 걸린 옅은 구름 (#29, Claude가 정한 결정): 비가 갠 뒤의 피요르드에서 벽에 걸려 천천히 흐르는 구름.
// 벽의 겉면을 45 m 앞에서 따라가는 띠(world.gd의 _wisps)에 그린다. 벽을 뚫지 않으므로 깊이를 읽어 부드럽게 섞을 필요가 없다.
// UV: x는 벽을 따라 잰 자리(m), y는 띠의 아래(0)에서 위(1). UV2: 띠의 길이와 두께(m). COLOR.r: 띠마다의 난수
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;
#include "res://shaders/review_mask.gdshaderinc"

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 lit = vec3(0.89, 0.91, 0.95);   // 선형 값. world.gd의 _apply_wisps가 날씨의 구름 빛을 넣는다
uniform vec3 shade = vec3(0.42, 0.48, 0.57);
uniform float strength = 0.6;

varying float seed;

void vertex() {
	seed = COLOR.r;
}

void fragment() {
	if (review_mask > 0.5) discard;
	float len = UV2.x;
	float s = UV.x;
	float u = s / len;
	float h = UV.y * UV2.y;
	float t = TIME;
	// 큰 덩이(170 m), 뭉게진 가장자리(130 m), 풀린 끝(40 m). 서로 다른 빠르기로 흘러서 모양이 천천히 바뀐다
	float n1 = textureLod(noise_b, vec2(s * 0.00039 - t * 0.00045, h * 0.0005 + seed), 2.0).r;
	float n2 = textureLod(noise_b, vec2(s * 0.00052 - t * 0.0008, h * 0.00085 - t * 0.0001 + seed * 3.7), 2.5).r;
	float n3 = textureLod(noise_b, vec2(s * 0.0017 - t * 0.0021, h * 0.0024 + seed * 1.3), 1.5).r;
	// 띠는 곧지 않고 벽을 따라 오르내리며, 두꺼운 곳과 끊기는 곳이 있다
	float cy = 0.42 + 0.55 * (textureLod(noise_a, vec2(s * 0.0011 - t * 0.0003, seed), 0.0).r - 0.5);
	float w = mix(0.14, 0.56, smoothstep(0.34, 0.60, n1));
	float prof = 1.0 - abs(UV.y - cy) / w * (UV.y > cy ? 0.80 : 1.25); // 아래쪽은 납작하고 위쪽은 피어오른다
	float d = prof * 0.80 + (n2 - 0.5) * 1.5 + (n3 - 0.5) * 0.60;
	float a = smoothstep(-0.02, 1.0, d);
	a *= smoothstep(0.0, 0.22, u) * smoothstep(1.0, 0.78, u) * smoothstep(0.0, 0.16, UV.y) * smoothstep(1.0, 0.78, UV.y);
	float light = clamp(0.25 + (UV.y - cy) * 1.3 + (n2 - 0.5) * 1.1 + a * 0.35, 0.0, 1.0);
	ALBEDO = mix(shade, lit, light);
	ALPHA = a * strength;
}
