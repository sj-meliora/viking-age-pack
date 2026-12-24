// 식구의 머리카락 (#44). 양면으로 그리는 얇은 다발이라 빛을 등진 쪽이 새까만 판으로 보였다. 머리카락은 빛이 사이로 새어 들므로,
// 볕을 넓게 번지게 하고 뒤에서 든 볕도 조금 비친다.
shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx;

uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tone = vec3(0.80);
uniform float fill = 0.0;
uniform vec3 fill_color = vec3(1.0, 0.86, 0.68);
uniform float wrap = 0.45;
uniform float through = 0.16;

void fragment() {
	vec4 c = texture(tex, UV);
	ALBEDO = c.rgb * tone;
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = 0.45;
	ROUGHNESS = 0.58;
	SPECULAR = 0.18;
	EMISSION = ALBEDO * fill_color * fill;
	AO_LIGHT_AFFECT = 0.0;
	LIGHT_VERTEX = VERTEX + NORMAL * 0.010;           // 스스로 드리운 그림자의 얼룩을 없앤다 (skin.gdshader와 같다)
}

void light() {
	float nl = dot(NORMAL, LIGHT);
	float d = max((nl + wrap) / ((1.0 + wrap) * (1.0 + wrap)), 0.0) + through * max(-nl, 0.0);
	DIFFUSE_LIGHT += LIGHT_COLOR / PI * d * ATTENUATION;
	float nh = clamp(dot(NORMAL, normalize(VIEW + LIGHT)), 0.0, 1.0);
	SPECULAR_LIGHT += LIGHT_COLOR * pow(nh, 22.0) * 0.05 * max(nl, 0.0) * SPECULAR_AMOUNT * ATTENUATION;
}
