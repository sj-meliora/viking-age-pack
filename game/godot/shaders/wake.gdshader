// 배가 물에 남긴 자취를 위에서 내려다본 그림 (#61, Claude가 정한 결정). wake.gd가 자취의 모양을 만들고, 물의 셰이더(water.gdshader)가 읽는다.
// R: 솟은 높이(0.1 m가 1), G: 거품, B: 휘저어져 잔물결이 죽은 몫. 겹치면 더해진다
shader_type canvas_item;
render_mode blend_add, unshaded;

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;

varying vec4 val; // 값 둘, 종류(0 물결, 1 휘저은 길, 2 소용돌이), 저마다 다른 수(휘저은 길에서는 반폭, m)

void vertex() {
	val = CUSTOM0;
}

void fragment() {
	vec4 o = vec4(0.0);
	if (val.z < 0.5) {
		// 이물에서 양옆으로 벌어지는 물결: 비스듬한 짧은 등성이가 깃털처럼 늘어선다. UV.x 가로(-1~1), UV.y 물결의 위상(바퀴)
		float e = exp(-UV.x * UV.x * 3.2) * (1.0 - smoothstep(0.8, 1.0, abs(UV.x)));
		// 물에 머무는 무늬로 등성이를 휘고 끊는다. 고르게 두면 등성이마다 밝은 띠를 붙인 것처럼 매끈해 보인다
		vec2 m = vec2(UV.x * 1.7, val.w);
		float n = texture(noise_b, m * 0.031).r;
		float n1 = texture(noise_b, mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80)) * m * 0.083 + 0.3).r;
		float c = 0.5 + 0.5 * cos((UV.y + (n - 0.5) * 0.30 + (n1 - 0.5) * 0.12) * TAU);
		o.r = val.x * e * c * (0.4 + 0.6 * c) * mix(0.45, 1.25, smoothstep(0.30, 0.70, n1 * 0.6 + n * 0.4)); // 등성이는 좁고 골은 넓다
		// 뱃머리에서 갈라져 나온 물결의 마루가 부서진 흰 물. 뒤로 갈수록 엷어진다
		float torn = texture(noise_b, m * 0.21 + 0.7).r;
		o.g = val.y * smoothstep(1.0, 0.35, abs(UV.x)) * smoothstep(0.30, 0.95, c) * smoothstep(0.40, 0.66, torn + 0.22 * val.y);
	} else if (val.z < 1.5) {
		// 배가 휘저은 가운데 길: UV.y는 물 위에 놓인 거리(m)라서 무늬가 물에 머문다
		float x = abs(UV.x);
		vec2 m = vec2(UV.x * val.w, UV.y); // 물 위의 거리(m). 가로를 반폭으로 나눈 채로 읽으면 넓은 배의 자취에서 무늬가 옆으로 늘어난다
		float n = texture(noise_b, m * 0.07).r * 0.6 + texture(noise_b, mat2(vec2(0.72, 0.69), vec2(-0.69, 0.72)) * m * 0.19 + 0.4).r * 0.4;
		float side = smoothstep(1.0, 0.55, x + (n - 0.5) * 0.7);
		o.g = val.x * side * smoothstep(0.34, 0.86, n + 0.06 * x);
		o.b = val.y * side;
		o.r = val.y * side * n * 0.12;
	} else {
		// 노가 남긴 소용돌이: 고리가 번지고, 가운데의 거품이 돌며 사그라든다. val.x 나이(0~1), val.y 세기.
		// 고르고 둥근 고리는 도장을 찍은 것처럼 보여서, 고리를 찌그러뜨리고 군데군데 끊는다
		float a = val.x;
		float r0 = length(UV);
		float th = 3.2 * exp(-r0 * 2.2) * (1.0 + 0.8 * a) + val.w * TAU;
		vec2 q = mat2(vec2(cos(th), sin(th)), vec2(-sin(th), cos(th))) * UV;
		float n = texture(noise_b, q * 0.055 + val.w * 7.3).r * 0.6 + texture(noise_b, q * 0.14 + val.w * 3.1).r * 0.4;
		float m = texture(noise_b, UV * 0.030 + val.w * 5.7).r;
		float r = r0 * (1.0 + (m - 0.5) * 0.9);
		float ring = mix(0.20, 0.78, sqrt(a));
		float w = mix(0.11, 0.19, a);
		float fade = (1.0 - a) * (1.0 - a) * val.y * smoothstep(1.0, 0.8, r0);
		o.r = fade * (0.30 * exp(-pow((r - ring) / w, 2.0)) * smoothstep(0.25, 0.6, m) + 0.30 * (n - 0.35) * smoothstep(0.8, 0.1, r));
		o.g = val.y * (1.0 - smoothstep(0.10, 0.62, a)) * smoothstep(0.75, 0.10, r) * smoothstep(0.42, 0.70, n + 0.10 * (1.0 - a));
		o.b = fade * 0.9 * smoothstep(0.95, 0.3, r);
	}
	o.a = 1.0; // 더하는 섞기는 알파를 곱한다
	COLOR = o;
}
