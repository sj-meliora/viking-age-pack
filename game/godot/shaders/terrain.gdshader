// 땅: 풀밭과 마른 풀, 흙, 경사진 곳의 바위를 노이즈로 섞는다. 색은 세계 좌표에서 잡아서 이음매가 없다.
shader_type spatial;
render_mode diffuse_burley;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 grass_a : source_color = vec3(0.21, 0.22, 0.06);
uniform vec3 grass_b : source_color = vec3(0.32, 0.31, 0.09);
uniform vec3 dry : source_color = vec3(0.42, 0.38, 0.17);
uniform vec3 dirt : source_color = vec3(0.30, 0.24, 0.17);
uniform vec3 rock : source_color = vec3(0.38, 0.37, 0.35);
uniform float path_radius = 0.0;
// 롱하우스의 마당 (world.gd의 yard_grass와 같은 자리): 처마 밑의 젖은 흙, 문 앞에서 나가는 길과 자갈
uniform vec4 house = vec4(0.0, 0.0, 1.0, 0.0); // 가운데의 x, z와 돌린 각의 cos, sin
uniform vec2 house_half = vec2(0.0);
uniform vec2 path_a; // 문 앞
uniform vec2 path_b;
uniform vec2 path_c;
uniform vec3 soil : source_color = vec3(0.16, 0.13, 0.10);
uniform vec3 gravel : source_color = vec3(0.40, 0.39, 0.36);

varying vec3 wpos;

float seg_dist(vec2 p, vec2 a, vec2 b) {
	vec2 ab = b - a;
	float t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
	return length(a + ab * t - p);
}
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
	// 마당: 벽 둘레는 처마에서 떨어지는 물에 젖은 검은 흙이고, 문 앞과 길은 밟혀서 흙과 자갈이 드러난다
	float yard = 0.0;
	float grav = 0.0;
	if (house_half.x > 0.1) {
		vec2 d0 = p - house.xy;
		vec2 l = vec2(d0.x * house.z - d0.y * house.w, d0.x * house.w + d0.y * house.z);
		float dh = length(max(abs(l) - house_half, 0.0));
		float wet = 1.0 - smoothstep(0.5, 1.5 + n3 * 0.9, dh);
		float pd = min(seg_dist(p, path_a, path_b), seg_dist(p, path_b, path_c));
		float lane = 1.0 - smoothstep(0.35, 0.9 + n3 * 0.5, pd);
		float door = 1.0 - smoothstep(1.3, 2.8 + n2, length(p - path_a));
		yard = max(wet, max(lane, door) * 0.92);
		float pebble = smoothstep(0.52, 0.68, texture(noise_b, p * 3.1).r) * smoothstep(0.3, 0.6, texture(noise_b, p * 0.5 + 0.2).r);
		grav = max(lane, door) * pebble;
		col = mix(col, soil * (0.7 + 0.6 * n4), yard);
		col = mix(col, gravel * (0.75 + 0.5 * n4), grav * 0.85);
	}
	float slope = 1.0 - wnorm.y;
	float rk = smoothstep(0.22, 0.42, slope + (n3 - 0.5) * 0.12);
	col = mix(col, rock * (0.75 + 0.5 * n3), rk);
	col *= 0.82 + 0.36 * n4;
	float snow = smoothstep(105.0, 130.0, wpos.y + (n1 - 0.5) * 50.0) * (1.0 - smoothstep(0.35, 0.6, slope));
	col = mix(col, vec3(0.9, 0.92, 0.95), snow);
	ALBEDO = col;
	ROUGHNESS = mix(mix(mix(0.96, 0.85, rk), 0.78, yard), 0.6, snow);
	NORMAL_MAP = texture(detail_normal, p * 0.9).rgb;
	NORMAL_MAP_DEPTH = mix(0.7, 1.4, max(max(bare, rk), grav));
}
