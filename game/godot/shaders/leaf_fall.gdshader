// 가을의 자작나무에서 떨어지는 잎과 나무 밑에 쌓인 잎 (#33, Claude가 정한 결정). 그리기 호출은 하나다.
// 인스턴스의 자리는 잎이 닿는 땅이고, INSTANCE_CUSTOM: r 무작위 값, g 떨어지기 시작하는 높이(m, 0이면 땅에 누운 잎), b 빛깔, a 크기.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, world_vertex_coords, diffuse_lambert_wrap;

#include "res://shaders/review_mask.gdshaderinc"
global uniform float wind_strength;
global uniform vec3 hero_pos;
varying vec3 v_col;

mat3 turn(vec3 k, float a) {
	float c = cos(a), s = sin(a), t = 1.0 - c;
	return mat3(vec3(t * k.x * k.x + c, t * k.x * k.y + s * k.z, t * k.x * k.z - s * k.y),
		vec3(t * k.x * k.y - s * k.z, t * k.y * k.y + c, t * k.y * k.z + s * k.x),
		vec3(t * k.x * k.z + s * k.y, t * k.y * k.z - s * k.x, t * k.z * k.z + c));
}

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 q = VERTEX - root;
	float r = INSTANCE_CUSTOM.r;
	float h0 = INSTANCE_CUSTOM.g;
	float d = distance(root, CAMERA_POSITION_WORLD);
	// 멀면 잎이 화소보다 작아져 반짝이므로 조금 키우고, 더 멀면 거둔다
	float s = INSTANCE_CUSTOM.a * max(1.0, d * 0.055) * (1.0 - smoothstep(24.0, 32.0, d));
	q *= s;
	vec3 n = vec3(0.0, 1.0, 0.0);
	vec3 at = root;
	if (h0 > 0.01) {
		// 떨어지는 데 h0 / 0.75초, 땅에 닿은 뒤 잠깐 머물다가 다시 떨어진다
		float T = h0 / 0.75 + 5.0;
		float t = fract(TIME / T + r * 7.31) * T;
		float y = max(h0 - 0.75 * t, 0.0);
		float w = min(y * 2.0, 1.0);
		float sway = TIME * (1.5 + r) + r * 40.0;
		at += vec3(sin(sway) * 0.28 * w - y * 0.33, y + 0.02 + sin(sway * 2.0) * 0.05 * w, cos(sway * 0.8) * 0.22 * w - y * 0.18);
		mat3 m = turn(normalize(vec3(r - 0.5, 0.35, fract(r * 5.7) - 0.5)), (sway * 1.6) * w);
		q = m * q;
		n = m * n;
	} else {
		// 주인공이 지나가면 발에 채여 조금 밀린다
		vec2 away = root.xz - hero_pos.xz;
		float push = 1.0 - smoothstep(0.1, 0.45, length(away));
		at.xz += normalize(away + vec2(1e-4)) * push * 0.12;
	}
	VERTEX = at + q;
	NORMAL = normalize(mix(n * sign(n.y + 1e-4), vec3(0.0, 1.0, 0.0), 0.5));
	float b = INSTANCE_CUSTOM.b;
	v_col = mix(mix(vec3(0.62, 0.37, 0.055), vec3(0.50, 0.185, 0.030), smoothstep(0.25, 0.75, b)), vec3(0.22, 0.105, 0.040), smoothstep(0.78, 1.0, b));
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	ALBEDO = v_col * (0.82 + 0.30 * abs(UV.x - 0.5) * 2.0); // 가운데 잎맥이 조금 짙다
	ROUGHNESS = 0.85;
	SPECULAR = 0.12;
	BACKLIGHT = v_col * 0.45;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
