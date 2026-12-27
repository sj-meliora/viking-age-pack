// 물에 뜬 배의 널: 롱하우스의 널과 같은 그림에, 물에 닿아 젖은 띠와 물에서 되비친 빛을 더한다. (#60, Claude가 정한 결정)
// 젖은 띠는 배가 기울어도 물의 높이(월드의 y = 0)를 따라간다. 배 안쪽의 널에는 넣지 않는다
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 tint = vec3(1.0);
uniform float nrm = 1.0;
uniform float rough = 1.0;
uniform float wet_top = 0.075;  // 물 위로 젖어 있는 높이 (m)
uniform float oar = 0.0;         // 1이면 노: 날 쪽(+x)이 젖고, 물에 잠긴 몫은 그리지 않는다 (#61)
uniform float soak = 0.0;        // 노의 날이 젖은 정도. 저을 때에만 젖는다
uniform vec3 sea_light = vec3(0.0); // 물에서 되비친 하늘의 빛. world.gd가 시각과 날씨에 맞춰 넣는다
global uniform float fsr_bias;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
uniform float swept = 0.0; // 사람이 타면 배와 노의 눈을 털어 낸다

varying float wy;
varying float outer;
varying vec3 lpos;

void vertex() {
	wy = (MODEL_MATRIX * vec4(VERTEX, 1.0)).y;
	lpos = VERTEX;
	outer = smoothstep(0.0, 0.25, NORMAL.x * sign(VERTEX.x) + 0.35 * NORMAL.z * sign(VERTEX.z)) * (1.0 - oar); // 바깥을 보는 널
}

void fragment() {
	if (oar > 0.5 && wy < -0.015) discard; // 비친 그림에서 물 밑의 날이 물 위로 뒤집혀 보이지 않게 한다
	vec3 c = texture(color_tex, UV, fsr_bias).rgb * COLOR.rgb * tint;
	float up = (INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y;
	float edge = wet_top * (0.55 + 0.9 * texture(noise_b, vec2(lpos.z * 0.55, 0.3)).r);
	float wet = (1.0 - smoothstep(edge * 0.55, edge * 1.35, wy)) * outer;
	wet = max(wet, oar * soak * smoothstep(1.15, 1.45, lpos.x));
	c *= 1.0 - 0.45 * wet; // 젖은 나무는 짙다
	ALBEDO = c;
	NORMAL_MAP = texture(normal_tex, UV, fsr_bias).rgb;
	NORMAL_MAP_DEPTH = nrm * (1.0 - 0.5 * wet);
	if (snow_amount > 0.001) ALBEDO = mix(ALBEDO, SNOW_COL, snow_on(up, dot(c, vec3(0.4)), 0.5, 0.8) * (1.0 - wet) * (1.0 - swept));
	ROUGHNESS = mix(rough, 0.32, wet * 0.8);
	SPECULAR = mix(0.2, 0.5, wet);
	EMISSION = ALBEDO * sea_light * outer * (0.62 - 0.38 * up) * (1.0 - smoothstep(0.0, 0.9, wy) * 0.6);
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
