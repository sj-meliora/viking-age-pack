// 자작나무 껍질: 흰 바탕에 가로로 긴 검은 무늬, 밑동은 거칠고 어둡다. UV.x는 둘레, UV.y는 높이(위가 0)다.
shader_type spatial;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform float seed = 0.0;

varying float wy;

void vertex() {
	wy = (MODEL_MATRIX * vec4(VERTEX, 1.0)).y;
}

void fragment() {
	vec2 uv = vec2(UV.x, wy * 0.35 + seed);
	float n = texture(noise_b, vec2(uv.x * 1.0, uv.y * 9.0)).r;
	float marks = smoothstep(0.66, 0.72, n);
	float big = smoothstep(0.62, 0.7, texture(noise_a, vec2(uv.x * 0.7, uv.y * 1.8)).r);
	vec3 col = mix(vec3(0.86, 0.85, 0.80), vec3(0.08, 0.08, 0.07), max(marks, big * 0.85));
	float base = 1.0 - smoothstep(0.2, 1.4, wy);
	col = mix(col, vec3(0.22, 0.20, 0.17) * (0.7 + 0.6 * n), base * 0.85);
	ALBEDO = col;
	ROUGHNESS = 0.8;
}
