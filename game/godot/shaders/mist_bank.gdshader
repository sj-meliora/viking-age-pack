// 물 위와 풀밭의 낮은 곳을 흐르는 안개 덩이 (#40, Claude가 정한 결정): 카메라를 보는 낮고 넓은 카드에 그린다. 물에 닿는 아래쪽을 먼저 지워서,
// 물과 만나는 자리에 곧은 선이 생기지 않는다. INSTANCE_CUSTOM: x 난수, y 폭(m), z 높이(m), w 짙기
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled;
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/haze.gdshaderinc"

uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform float strength = 0.0;

varying flat vec4 ins;
varying vec3 wp;
varying float fade;

void vertex() {
	ins = INSTANCE_CUSTOM;
	vec3 root = MODEL_MATRIX[3].xyz;
	vec2 to = CAMERA_POSITION_WORLD.xz - root.xz;
	float dist = length(to);
	to /= max(dist, 0.001);
	vec3 right = vec3(to.y, 0.0, -to.x);
	wp = root + right * VERTEX.x * ins.y + vec3(0.0, (VERTEX.y + 0.5) * ins.z, 0.0);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wp, 1.0)).xyz;
	float near = 8.0 + ins.y * 0.12; // 작은 덩이는 가까이까지 다가와도 된다
	fade = smoothstep(near, near * 3.0, dist) * smoothstep(1900.0, 1100.0, dist);
}

void fragment() {
	if (review_mask > 0.5) discard;
	float x = UV.x;
	float h = 1.0 - UV.y;
	float s = (x - 0.5) * ins.y * (ins.z < 5.0 ? 5.0 : 1.0); // 풀밭의 작은 덩이는 무늬도 잘게
	float n1 = textureLod(noise_b, vec2(s * 0.0016 + ins.x * 7.0 - TIME * 0.0011, h * ins.z * 0.0022 + ins.x), 1.5).r;
	float n2 = textureLod(noise_b, vec2(s * 0.0052 + ins.x * 3.0 - TIME * 0.0026, h * ins.z * 0.0085 - TIME * 0.0006), 1.0).r;
	float top = 0.35 + 0.75 * (n1 - 0.25);
	float body = smoothstep(0.0, ins.z < 5.0 ? 0.4 : 0.16, h) * smoothstep(top + 0.38, top - 0.22, h + (n2 - 0.5) * 0.55) * smoothstep(1.0, 0.70, h); // 카드의 윗변에서 끝난다: 끝까지 짙으면 자로 그은 듯한 가로선이 보였다
	float side = smoothstep(0.0, 0.24, x) * smoothstep(1.0, 0.76, x);
	vec3 v = normalize(wp - CAMERA_POSITION_WORLD);
	ALBEDO = mist_rgb(v, haze_dir) * (1.0 + 0.10 * (h - 0.3));
	ALPHA = body * side * fade * ins.w * strength;
}
