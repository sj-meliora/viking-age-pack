// 바자울과 문 (pipeline/structures/wattle.py). 가까운 칸은 가지 하나하나의 메시이고, 먼 칸은 옆에서 구운 그림 한 장이다.
// 먼 칸은 farm.gd가 셰이더의 앞에 #define CARD를 넣어서 그림의 투명한 자리를 잘라낸다. (#18, Claude가 정한 결정)
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float tone = 1.0;
uniform float grey = 0.35;  // 비바람에 바랜 정도
uniform float cut = 0.45;
global uniform float fsr_bias;
// 먼 울타리 (사용자가 0.1.76에서 "멀리서 보면 지글거리는 패턴으로 보여"라고 했다): 가지가 화소보다 가늘어지면 밝고 어두운 가지와
// 뚫린 틈이 화소마다 번갈아 걸려서 얼룩덜룩하게 깨진다. 멀수록 그림을 흐리게 읽고, 가지의 명암과 굴곡을 줄이고, 틈을 메운다
uniform float calm = 1.0;       // 0이면 전과 같다 (시험용)
uniform float calm_near = 9.0;  // 이 거리(m)부터 줄이기 시작한다
uniform float calm_far = 34.0;  // 여기에서 다 줄인다
// 볕을 받은 풀밭에서 되비쳐 그늘진 면을 밝히는 빛 (선형, 날씨마다 farm.gd가 넣는다). 이것이 없으면 해를 등진 울타리가 거의 검다
uniform vec3 bounce = vec3(0.30, 0.29, 0.17);

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"

void fragment() {
	float far_k = calm * smoothstep(calm_near, calm_far, length(VERTEX));
#ifdef CARD
	vec4 c = texture(color_tex, UV, (0.5 + fsr_bias * 0.5) * calm);
	vec4 av = textureLod(color_tex, UV, 5.0);
	c.rgb = mix(c.rgb, av.rgb, 0.62 * far_k);
	// 틈으로는 뒤의 풀이 비친다. 멀리서는 틈을 하나하나 뚫지 않고 그늘진 가지로 메운다. 위아래의 들쭉날쭉한 끝은 남긴다
	float hole = (1.0 - smoothstep(0.25, 0.75, c.a)) * smoothstep(0.45, 0.62, av.a);
	c.rgb *= 1.0 - 0.34 * hole;
	c.a = mix(c.a, max(c.a, smoothstep(0.40, 0.58, av.a)), smoothstep(0.0, 0.5, far_k));
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = cut;
#else
	vec4 c = texture(color_tex, UV, fsr_bias * 0.5 * calm);
	// 카메라가 울타리에 바짝 붙으면 가지가 화면을 막지 않게 점무늬로 비쳐 보인다
	float d = distance(CAMERA_POSITION_WORLD, (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz);
	if (d < 0.9) {
		vec2 q = floor(FRAGCOORD.xy);
		float th = fract(52.9829189 * fract(dot(q, vec2(0.06711056, 0.00583715))));
		if (d < 0.3 + 0.6 * th) discard;
	}
#endif
	vec3 col = c.rgb * COLOR.rgb;
	float l = dot(col, vec3(0.3, 0.55, 0.15));
	ALBEDO = mix(col, vec3(l) * vec3(1.03, 1.0, 0.94), grey) * tone;
	NORMAL_MAP = texture(normal_tex, UV, (0.5 + fsr_bias * 0.5) * calm).rgb;
	NORMAL_MAP_DEPTH = 1.0 - 0.75 * far_k;
	vec3 wn = (INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz;
	// 겨울: 누운 가지의 윗면과 말뚝의 머리, 건초더미의 위에 눈이 얹힌다 (#33)
	if (snow_amount > 0.001) ALBEDO = mix(ALBEDO, SNOW_COL, snow_on(wn.y, l * 1.6, 0.42, 0.72));
	EMISSION = ALBEDO * bounce * (0.75 - 0.35 * wn.y);
	ROUGHNESS = 0.92;
	SPECULAR = 0.2;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_STRUCTURE); }
}
