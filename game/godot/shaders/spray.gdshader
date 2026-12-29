// 뱃머리가 물을 가를 때 튀는 물보라 (#78, Claude가 정한 결정). spray.gd가 조각의 자리와 나이를 정한다.
// 조각 하나는 둥근 점이 아니라 물의 얇은 막이다. 튀는 순간에는 이어져 있다가, 나이가 들수록 성글게 흩어진다.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled, diffuse_lambert_wrap, specular_disabled;

uniform float froth = 1.0; // 밤의 물거품의 밝기 (sea.gd의 NIGHT_LAND)
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;

uniform float wild = 0.0;  // 겨울의 큰 파도 (sea_weather.gd): 물보라가 더 희고 짙다

varying vec4 bit; // 나이(0~1), 저마다 다른 수, 세기, 물안개인가(1)

void vertex() {
	bit = INSTANCE_CUSTOM;
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	// 테두리를 조각마다 다르게 일그러뜨리고, 무늬는 튀는 쪽(UV.y)으로 늘인다. 고른 원이면 민들레 홀씨처럼 보인다
	float w = texture(noise_b, UV * 0.09 + vec2(bit.y * 5.3, bit.y * 1.7)).r;
	float r = length(q) * (0.70 + 1.10 * w);
	float n = texture(noise_b, UV * 0.16 + vec2(bit.y * 7.1, bit.y * 3.3)).r * 0.45 + texture(noise_b, UV * vec2(0.58, 0.24) + vec2(bit.y * 2.7, bit.y * 9.1)).r * 0.55;
	float edge = mix(0.38, 0.60, bit.x) + 0.20 * r;
	float a = smoothstep(edge, edge + 0.22, n) * smoothstep(1.0, 0.45, r);
	ALBEDO = mix(vec3(0.62, 0.67, 0.70), vec3(0.86, 0.90, 0.93), wild) * froth;
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz + vec3(0.0, 0.0, 0.35)); // 물방울은 온 하늘의 빛을 받는다
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	ALPHA = a * bit.z * (1.0 - bit.x * bit.x) * mix(0.80, 1.0, wild);
	if (bit.w > 0.5) { // 물안개: 테두리도 줄도 없는 부드러운 덩이. 피어오르며 커지고 옅어진다
		float m = smoothstep(1.0, 0.0, length(q) * (0.80 + 0.55 * w)) * smoothstep(0.18, 0.75, n);
		ALPHA = m * bit.z * smoothstep(0.0, 0.12, bit.x) * (1.0 - bit.x) * 0.60;
	}
}
