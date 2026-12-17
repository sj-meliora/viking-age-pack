// 땅: 풀밭과 마른 풀, 흙, 경사진 곳의 바위를 노이즈로 섞는다. 색은 세계 좌표에서 잡아서 이음매가 없다.
shader_type spatial;
render_mode diffuse_burley;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 grass_a : source_color = vec3(0.12, 0.19, 0.05);
uniform vec3 grass_b : source_color = vec3(0.20, 0.27, 0.08);
uniform vec3 dry : source_color = vec3(0.36, 0.36, 0.16);
uniform vec3 dirt : source_color = vec3(0.30, 0.24, 0.17);
uniform vec3 rock : source_color = vec3(0.38, 0.37, 0.35);
uniform float path_radius = 0.0;

varying vec3 wpos;
varying vec3 wnorm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 p = wpos.xz;
	float n1 = texture(noise_a, p * 0.013).r;
	float n2 = texture(noise_a, p * 0.071 + 0.37).r;
	float n3 = texture(noise_b, p * 0.43).r;
	float n4 = texture(noise_b, p * 2.1).r;
	vec3 g = mix(grass_a, grass_b, smoothstep(0.35, 0.75, n1));
	g = mix(g, dry, smoothstep(0.6, 0.9, n2 * 0.8 + n1 * 0.3) * 0.4);
	// 흙이 드러난 자리: 군데군데의 얼룩과, 사람이 다녀서 풀이 닳은 둥근 길
	float bare = smoothstep(0.7, 0.8, n2 * 0.75 + n3 * 0.35) * mix(0.8, 0.35, smoothstep(20.0, 40.0, length(p)));
	float r = length(p);
	float path = 1.0 - smoothstep(0.0, 1.1 + n3 * 0.8, abs(r - path_radius));
	bare = max(bare, path * step(0.5, path_radius) * 0.85);
	vec3 col = mix(g, dirt * (0.8 + 0.4 * n4), bare);
	float slope = 1.0 - wnorm.y;
	float rk = smoothstep(0.22, 0.42, slope + (n3 - 0.5) * 0.12);
	col = mix(col, rock * (0.75 + 0.5 * n3), rk);
	col *= 0.82 + 0.36 * n4;
	float snow = smoothstep(105.0, 130.0, wpos.y + (n1 - 0.5) * 50.0) * (1.0 - smoothstep(0.35, 0.6, slope));
	col = mix(col, vec3(0.9, 0.92, 0.95), snow);
	ALBEDO = col;
	ROUGHNESS = mix(mix(0.96, 0.85, rk), 0.6, snow);
	NORMAL_MAP = texture(detail_normal, p * 0.9).rgb;
	NORMAL_MAP_DEPTH = mix(0.7, 1.4, max(bare, rk));
}
