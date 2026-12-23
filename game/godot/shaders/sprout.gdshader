// 봄의 밭에 돋은 보리와 귀리의 싹 (#33, Claude가 정한 결정): 봄에는 밭의 포기(crops.gd의 MultiMesh)가 메시를 이 풀 다발로 바꾼다.
// 포기의 자리는 고르게 흩어져 있으므로, 땅(terrain.gdshader)의 이랑과 같은 식으로 가장 가까운 이랑의 등에 옮겨 심는다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
global uniform vec3 hero_pos;
global uniform float wind_strength;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform float tall = 0.85;     // 다발(높이 13~25 cm)에 곱하는 키
uniform float px_w = 0.0010;   // 잎의 폭의 아래 끝: 거리(m)마다의 반폭(m)
uniform float fade_start = 17.0;
uniform float fade_end = 25.0;
varying float v_h;
varying float v_k;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 q = VERTEX - root;
	float rnd = INSTANCE_CUSTOM.r;
	v_h = clamp(q.y / 0.22, 0.0, 1.0);
	// 땅의 이랑: sin(z * 8.976 + (n2 - 0.5) * 1.2)의 마루
	float n2 = textureLod(noise_a, root.xz * 0.071 + 0.37, 0.0).r;
	float ph = root.z * 8.976 + (n2 - 0.5) * 1.2 - 1.5708;
	float dz = (round(ph / 6.28318) * 6.28318 - ph) / 8.976;
	float d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float k = 1.0 - smoothstep(fade_start, fade_end, d);
	q.xz *= vec2(0.62, 0.42);
	q.y *= tall * mix(0.75, 1.15, fract(rnd * 5.3)) * k;
	vec3 sd = normalize(cross(vec3(0.0, 1.0, 0.0), NORMAL) + vec3(1e-5));
	q += sd * (UV.x - 0.5) * 2.0 * max(d * px_w - 0.006, 0.0);
	float gust = smoothstep(0.35, 0.72, texture(noise_a, root.xz * 0.021 - vec2(TIME * 0.045, TIME * 0.026)).r);
	q.xz += vec2(0.872, 0.490) * (0.2 + gust + 0.2 * sin(TIME * 2.3 + rnd * 6.28)) * wind_strength * 0.03 * v_h * v_h;
	vec2 away = root.xz + vec2(0.0, dz) - hero_pos.xz;
	float push = 1.0 - smoothstep(0.15, 0.50, length(away));
	q.xz += normalize(away + vec2(1e-4)) * push * 0.10 * v_h;
	q.y *= 1.0 - 0.55 * push;
	VERTEX = root + q + vec3(0.0, 0.03, dz);
	v_k = mix(0.82, 1.14, rnd) * mix(0.88, 1.10, smoothstep(0.3, 0.7, texture(noise_a, root.xz * 0.017 + 0.3).r));
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.7));
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	vec3 c = mix(vec3(0.085, 0.115, 0.030), vec3(0.205, 0.285, 0.070), smoothstep(0.0, 0.9, v_h)) * v_k;
	ALBEDO = c;
	ROUGHNESS = 0.9;
	SPECULAR = 0.08;
	BACKLIGHT = c * 0.35 * v_h;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_GRASS); }
}
