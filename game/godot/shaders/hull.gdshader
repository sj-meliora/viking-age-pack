// 물에 뜬 배의 널: 롱하우스의 널과 같은 그림에, 물에 닿아 젖은 띠와 물에서 되비친 빛을 더한다. (#60, Claude가 정한 결정)
// 젖은 띠는 배가 기울어도 물낯을 따라간다. 물낯은 배 둘레를 평면으로 본 것이다(집 앞의 물은 y = 0). 배 안쪽의 널에는 넣지 않는다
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
uniform vec3 water_at = vec3(0.0);  // 배가 있는 자리의 물낯 (월드, yard.gd)
uniform vec2 water_sl = vec2(0.0);  // 물낯의 기울기
uniform vec2 oar_wet = vec2(1.15, 1.45); // 날이 젖기 시작하는 곳과 다 젖은 곳 (노 구멍에서 m)
uniform float oar_px = 0.0;         // 여러 사람이 젓는 긴 노 (#64): 멀리서도 이 화소보다 가늘어지지 않게 한다. 가늘면 밝은 윗면과 어두운 밑면이 번갈아 보여 점선이 된다
uniform float sea_k = 1.0;          // 되비친 빛의 세기. 원해에서는 둘레가 모두 밝은 물이라 세다
global uniform float fsr_bias;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
uniform float swept = 0.0; // 사람이 타면 배와 노의 눈을 털어 낸다

varying float wy;
varying float outer;
varying vec3 lpos;

void vertex() {
	vec3 wv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wy = wv.y - water_at.y - dot(water_sl, wv.xz - water_at.xz); // 물낯에서 잰 높이
	lpos = VERTEX;
	if (oar_px > 0.0) {
		float px = 2.0 * -(VIEW_MATRIX * vec4(wv, 1.0)).z / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
		VERTEX.yz += NORMAL.yz * max(oar_px * px * 0.5 - 0.034, 0.0);
		UV.y += fract(float(INSTANCE_ID) * 0.618034); // 노마다 나뭇결의 자리를 옮긴다. 같으면 옹이가 한 줄로 이어져 갈색 얼룩으로 보인다
	}
	outer = smoothstep(0.0, 0.25, NORMAL.x * sign(VERTEX.x) + 0.35 * NORMAL.z * sign(VERTEX.z)) * (1.0 - oar); // 바깥을 보는 널
}

void fragment() {
	vec3 c = texture(color_tex, UV, fsr_bias).rgb * COLOR.rgb * tint;
	float up = (INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y;
	float edge = wet_top * (0.55 + 0.9 * texture(noise_b, vec2(lpos.z * 0.55, 0.3)).r);
	float wet = (1.0 - smoothstep(edge * 0.55, edge * 1.35, wy)) * outer;
	wet = max(wet, oar * soak * smoothstep(oar_wet.x, oar_wet.y, lpos.x));
	c *= 1.0 - 0.45 * wet; // 젖은 나무는 짙다
	ALBEDO = c;
	NORMAL_MAP = texture(normal_tex, UV, fsr_bias).rgb;
	NORMAL_MAP_DEPTH = nrm * (1.0 - 0.5 * wet);
	if (snow_amount > 0.001) ALBEDO = mix(ALBEDO, SNOW_COL, snow_on(up, dot(c, vec3(0.4)), 0.5, 0.8) * (1.0 - wet) * (1.0 - swept));
	ROUGHNESS = mix(rough, 0.32, wet * 0.8);
	SPECULAR = mix(0.2, 0.5, wet);
	// 아래로 벌어진 뱃전에 비치는 것은 하늘이 아니라 어두운 물이다. 그대로 두면 젖은 띠가 하늘빛을 받아 물가에 흰 줄이 생긴다. 원해에서만 쓴다 (#64)
	float below = smoothstep(0.10, -0.15, (INV_VIEW_MATRIX * vec4(reflect(-VIEW, NORMAL), 0.0)).y);
	SPECULAR *= 1.0 - below * outer * smoothstep(1.0, 1.05, sea_k);
	EMISSION = ALBEDO * sea_light * sea_k * outer * (0.62 - 0.38 * up) * (1.0 - smoothstep(0.0, 0.9, wy) * 0.6);
	// 원해에서는 배 안쪽의 널에도 밝은 바닥과 하늘에서 되비친 빛이 든다. 없으면 그늘진 안쪽이 새까맣다 (#79)
	EMISSION += ALBEDO * sea_light * max(sea_k - 1.0, 0.0) * (1.0 - outer) * (1.0 - oar) * 0.75;
	if (oar_px > 0.0) EMISSION = ALBEDO * sea_light * sea_k * (0.75 - 0.45 * up); // 물 위로 뻗은 노의 밑면에도 물에서 되비친 빛이 든다
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
