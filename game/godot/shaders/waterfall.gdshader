// 폭포: 건너편 벽의 골을 타고 내리는 흰 물줄기. UV.x는 폭(0~1), UV.y는 위에서 잰 길이(40 m에 1)다.
// 물줄기는 아래로 흐르는 결로 그리고, 가장자리와 위아래 끝은 흐리게 한다.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_lambert, specular_disabled;

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 water_col : source_color = vec3(0.86, 0.88, 0.90);
uniform float total = 15.0; // 물줄기의 길이 (40 m에 1)

void fragment() {
	float x = UV.x;
	float y = UV.y;
	float streak = texture(noise_b, vec2(x * 1.7, y * 0.6 - TIME * 0.35)).r;
	float streak2 = texture(noise_b, vec2(x * 4.3 + 0.3, y * 1.4 - TIME * 0.6)).r;
	float body = smoothstep(0.0, 0.35, x) * (1.0 - smoothstep(0.65, 1.0, x));
	float s = smoothstep(0.35, 0.7, streak * 0.6 + streak2 * 0.5);
	float ends = smoothstep(0.0, 0.4, y) * (1.0 - smoothstep(total - 0.7, total, y));
	ALBEDO = water_col * (0.85 + 0.15 * s);
	ALPHA = body * ends * mix(0.35, 0.9, s);
	EMISSION = water_col * 0.08;
}
