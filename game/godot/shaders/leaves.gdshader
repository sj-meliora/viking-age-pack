// 나뭇잎 카드: 잎 그림을 오려 내고, 바람에 흔들고, 뒤에서 비치는 빛을 받는다.
// 카드의 법선은 나무 머리의 가운데에서 바깥을 보게 만들어서, 머리 전체가 한 덩어리로 부드럽게 빛을 받는다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords;

global uniform float wind_strength;
uniform sampler2D leaf_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 tint : source_color = vec3(1.0);
uniform float alpha_cut = 0.45;

varying float shade;

void vertex() {
	float t = TIME;
	vec3 o = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float hgt = max(VERTEX.y - o.y, 0.0);
	float sway = sin(t * 1.3 + o.x * 0.3 + o.z * 0.2) * 0.04 * hgt;
	float flutter = sin(t * 6.0 + dot(VERTEX, vec3(3.1, 2.3, 1.7))) * 0.025;
	VERTEX.x += (sway + flutter) * wind_strength;
	VERTEX.z += (sway * 0.6 - flutter) * wind_strength;
	shade = COLOR.r;
}

void fragment() {
	vec4 c = texture(leaf_tex, UV);
	ALBEDO = c.rgb * tint * mix(0.45, 1.0, shade);
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_cut;
	ROUGHNESS = 0.7;
	SPECULAR = 0.3;
	BACKLIGHT = c.rgb * tint * 0.6;
}
