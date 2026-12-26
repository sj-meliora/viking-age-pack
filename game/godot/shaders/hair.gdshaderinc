// 머리카락의 셈. hair.gdshader(뚫고 막기)와 strand.gdshader(반투명)가 함께 쓴다
uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tone = vec3(0.70);
uniform float satur = 1.16;
uniform vec3 deep = vec3(0.0);                       // 가장 어두운 머리카락의 바탕색. 가닥 사이가 새까만 구멍으로 보이지 않게 한다 (사진에서는 짙은 갈색이다)
uniform float shade = 1.0;
#include "res://shaders/turn.gdshaderinc"
uniform mat3 to_rest = mat3(1.0);
uniform float fill = 0.0;
uniform vec3 fill_color = vec3(1.0, 0.86, 0.68);
uniform float wrap = 0.45;
uniform float through = 0.26;
uniform float ao = 0.42;
uniform float sheen = 2.6;                          // 머리카락에 비친 볕은 머리카락의 색을 띤다. 흰빛으로 두면 어두운 가닥에 허연 얼룩이 떴다 (#53)

uniform float portrait = 0.0;                       // 해의 방향을 얼굴의 앞쪽으로 당기는 정도. skin.gdshader와 같은 값과 방향을 쓴다
uniform vec3 key = vec3(0.22, 0.42, 0.88);
uniform float key_view = 0.0;                       // skin.gdshader와 같다
uniform float side_dim = 0.0;                       // skin.gdshader와 같다
uniform float sun = 1.0;                            // 머리카락이 받는 해의 빛의 몫. 해가 난 한낮에만 머리카락이 영상보다 밝았다
uniform float wide = 0.0;                           // skin.gdshader와 같다

uniform vec4 inner_color = vec4(0.0);                // 안쪽 면에 칠하는 고른 색과 그 몫. 어둡게만 하면 귀 위에서 검은 조각으로 보인다. 사진의 그 자리는 그늘진 갈색 머리카락이다
uniform float inner_dim = 0.0;                      // 흘러내린 머리의 안쪽 면(그림의 오른쪽 위 칸)을 어둡게 하는 몫. 바깥 가장자리(strand)도 같은 칸을 쓰므로 그림이 아니라 여기서 어둡게 한다

#ifdef SOFT
uniform vec2 fade = vec2(0.0);                      // 바깥 가장자리의 판을 옅게 하기 시작하는 각과 다 없애는 각(도). 이 판은 정면의 윤곽만 맡는다. 비스듬히 보면 결이 없는 탁한 띠로 드러났다. 0이면 늘 그린다
uniform float nudge = 0.004;                         // 판을 보는 쪽으로 당기는 거리(m). 판이 머리카락의 면과 거의 겹쳐 있어서, 그 면이 판을 뚫고 나와 밝은 조각으로 보였다
varying flat float v_show;
#endif
varying vec4 v_open;
varying flat float v_side;                           // 앞빛이 드는 쪽 (turn.gdshaderinc의 side_of)

void vertex() {
	v_open = (COLOR * 255.0 - 128.0) / 127.0;
	v_side = side_of(to_rest * INV_VIEW_MATRIX[2].xyz);
#ifdef SOFT
	vec3 eye = to_rest * INV_VIEW_MATRIX[2].xyz;
	float yaw = abs(degrees(atan(eye.x, eye.z)));
	VERTEX += normalize((inverse(MODEL_MATRIX) * vec4(CAMERA_POSITION_WORLD, 1.0)).xyz - VERTEX) * nudge;
	v_show = fade.y > 0.0 ? 1.0 - smoothstep(fade.x, fade.y, yaw) * (1.0 - smoothstep(125.0, 150.0, yaw)) : 1.0;
#endif
}

void fragment() {
	vec4 c = texture(tex, UV);
	ALBEDO = max(mix(vec3(dot(c.rgb, vec3(0.3, 0.6, 0.1))), c.rgb, satur), 0.0) * tone;
	ALBEDO = mix(ALBEDO, sqrt(ALBEDO * ALBEDO + deep * deep), smoothstep(0.0, 0.03, c.r - c.b)); // 푸른 머리띠에는 쓰지 않는다
	// 안쪽 면의 양 끝은 바깥 면과 이어지는 자리라 머리카락의 색을 둔다. 끝까지 어둡게 하면 귀 옆에 매끈한 갈색 조각이 비어져 나왔다
	float inside = inner_dim > 0.0 && UV.x > 0.754 && UV.y < 0.103 ? smoothstep(0.7575, 0.768, UV.x) * (1.0 - smoothstep(0.982, 0.9925, UV.x)) : 0.0;
	ALBEDO = mix(ALBEDO, mix(ALBEDO * (1.0 - inner_dim), inner_color.rgb, inner_color.a), inside);
	ALBEDO *= mix(turned(UV, to_rest * INV_VIEW_MATRIX[2].xyz), vec3(1.0), inside * inner_color.a);
	ALPHA = c.a;
#ifdef SOFT
	ALPHA *= v_show;
#else
	ALPHA_SCISSOR_THRESHOLD = 0.45;
#endif
	ROUGHNESS = 0.58;
	SPECULAR = 0.18;
	float o = clamp(1.05 - v_open.w, 0.0, 1.0);
	EMISSION = ALBEDO * fill_color * fill * mix(1.1, 1.0, o);
	AO = mix(1.0, o, ao);
	AO_LIGHT_AFFECT = 0.0;
}

void light() {
	vec3 l = to_rest * (INV_VIEW_MATRIX * vec4(LIGHT, 0.0)).xyz;
	vec3 sunward = LIGHT;
	if (portrait > 0.0 && LIGHT_IS_DIRECTIONAL) {
		l = normalize(mix(l, normalize(mix(normalize(key), to_rest * (INV_VIEW_MATRIX * vec4(normalize(key) * vec3(v_side, 1.0, 1.0), 0.0)).xyz, key_view)), portrait));
		sunward = (VIEW_MATRIX * vec4(transpose(to_rest) * l, 0.0)).xyz;
	}
	bool known = dot(v_open.xyz, v_open.xyz) >= 0.2;
	float nl = mix(dot(NORMAL, sunward), known ? dot(normalize(v_open.xyz), l) : dot(NORMAL, sunward), 0.55);      // 다발의 굴곡마다 밝고 어두운 얼룩이 지지 않게, 둘레가 트인 쪽을 함께 본다
	float o = !known ? 1.0 : smoothstep(-0.55, 0.15, dot(normalize(v_open.xyz), l) - v_open.w);
	float a = (LIGHT_IS_DIRECTIONAL ? shade * sun * (1.0 - side_dim * (1.0 - smoothstep(0.12, 0.78, (to_rest * INV_VIEW_MATRIX[2].xyz).z))) : ATTENUATION) * mix(LIGHT_IS_DIRECTIONAL ? mix(0.28, 0.55, portrait) : 0.28, 1.0, o);
	float d = max((nl + wrap) / ((1.0 + wrap) * (1.0 + wrap)), 0.0) + through * max(-nl, 0.0);
	if (LIGHT_IS_DIRECTIONAL) d = mix(d, (0.5 + 0.5 * nl) / (1.0 + wrap), portrait * wide);
	DIFFUSE_LIGHT += LIGHT_COLOR / PI * d * a;
	float nh = clamp(dot(NORMAL, normalize(VIEW + sunward)), 0.0, 1.0);
	SPECULAR_LIGHT += LIGHT_COLOR * pow(nh, 22.0) * 0.05 * max(nl, 0.0) * SPECULAR_AMOUNT * a * min(ALBEDO * sheen, vec3(1.0));
}
