// 식구의 살과 눈 (#44). 엔진의 기본 재질로는 볕 든 쪽이 하얗게 날아가고 눈구멍이 새까매서, 사용자가 "아내 얼굴이 뭐랄까 좀
// creepy 해 보여"라고 했다. 살은 빛이 속으로 번져서 그늘과의 경계가 부드럽고 붉다. 그 번짐을 여기서 셈한다.
shader_type spatial;
render_mode specular_schlick_ggx;

uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tone = vec3(0.64, 0.605, 0.585);        // 그림의 살빛에 섞인 스튜디오의 빛을 뺀다
uniform float satur = 1.12;
uniform vec3 wrap = vec3(0.46, 0.28, 0.22);         // 볕이 그늘 쪽으로 번지는 만큼. 붉은빛이 가장 멀리 번진다
uniform float fill = 0.0;                           // 땅과 옷에서 되비친 빛 (people.gd가 때마다 넣는다)
uniform vec3 fill_color = vec3(1.0, 0.86, 0.72);
uniform vec4 eye_rect = vec4(0.0);                  // 그림에서 눈알의 자리 (왼쪽 위, 크기). 0이면 눈이 없다
uniform vec2 gaze = vec2(0.0);                      // 눈동자를 옮긴 만큼 (눈알의 반지름에 대한 비)
uniform float eye_fill = 0.35;
uniform float lift = 1.9;                           // 눈구멍에 더하는 되비친 빛 (그림의 투명도에 자리가 적혀 있다)
uniform vec3 sun = vec3(0.74, 0.675, 0.65);           // 볕을 받은 살이 하얗게 날아가지 않게 누르는 몫
uniform float eye_shade = 0.45;
uniform float eye_tone = 0.62;

varying float v_f0;

void fragment() {
	vec2 uv = UV;
	vec2 q = eye_rect.z > 0.0 ? (UV - eye_rect.xy) / eye_rect.zw * 2.0 - 1.0 : vec2(9.0);
	bool eye = max(abs(q.x), abs(q.y)) < 1.0;
	// 눈동자는 그림을 밀어서 움직인다. 눈꺼풀의 그늘과 맺힌 빛은 눈동자를 따라가지 않으므로 여기서 그린다
	if (eye) uv = eye_rect.xy + (clamp(q - gaze, -0.97, 0.97) * 0.5 + 0.5) * eye_rect.zw;
	vec4 t = textureLod(tex, uv, eye ? 0.0 : textureQueryLod(tex, UV).y);
	vec3 c = t.rgb;
	float dip = clamp((1.0 - t.a) / 0.45, 0.0, 1.0);
	float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
	if (eye) {
		c *= eye_tone * (1.0 - eye_shade * smoothstep(0.10, -0.42, q.y)) * (1.0 - 0.35 * smoothstep(0.45, 0.95, abs(q.x)));
		vec2 g = (q - vec2(-0.13, -0.15)) / 0.075;
		c += 0.40 * exp(-dot(g, g));
		ROUGHNESS = 0.16;
		SPECULAR = 0.45;
		v_f0 = 0.036;
	} else {
		c = mix(vec3(l), c, satur) * tone;
		ROUGHNESS = 0.62;
		SPECULAR = 0.30;
		v_f0 = 0.024;
	}
	ALBEDO = c;
	EMISSION = c * fill_color * fill * (eye ? eye_fill : 1.0 + lift * dip);
	AO_LIGHT_AFFECT = 0.0;
	// 볕이 비스듬한 볼과 이마에는 살이 스스로 드리운 그림자가 반점처럼 얼룩진다. 그림자를 겉면에서 조금 띄운 자리에서 읽는다
	LIGHT_VERTEX = VERTEX + NORMAL * 0.014;
}

void light() {
	float nl = dot(NORMAL, LIGHT);
	vec3 w = (nl + wrap) / ((1.0 + wrap) * (1.0 + wrap));
	// 나뭇잎 그림자의 흐린 가장자리에는 화소마다 점무늬가 생긴다. 옷에서는 올로 보이지만 살에서는 반점으로 보여서, 이웃한 화소와 평균을 낸다
	float a0 = clamp(ATTENUATION, 0.0, 1.0);
	vec2 da = vec2(dFdxFine(a0), dFdyFine(a0)) * (1.0 - 2.0 * mod(floor(FRAGCOORD.xy), 2.0));
	a0 = clamp(a0 + 0.5 * (da.x + da.y), 0.0, 1.0);
	// 그림자의 가장자리도 붉은빛이 먼저 든다
	vec3 at = pow(vec3(a0), vec3(0.72, 1.0, 1.12));
	if (!LIGHT_IS_DIRECTIONAL) at = vec3(ATTENUATION);
	DIFFUSE_LIGHT += LIGHT_COLOR / PI * max(w, vec3(0.0)) * at * (LIGHT_IS_DIRECTIONAL ? sun : vec3(1.0));
	vec3 H = normalize(VIEW + LIGHT);
	float n = max(nl, 0.0), nv = max(dot(NORMAL, VIEW), 1e-4), nh = clamp(dot(NORMAL, H), 0.0, 1.0), lh = clamp(dot(LIGHT, H), 0.0, 1.0);
	float ag = ROUGHNESS * ROUGHNESS;
	float d = nh * ag, k = ag / max(1.0 - nh * nh + d * d, 1e-7);
	float V = 0.5 / max(mix(2.0 * n * nv, n + nv, ag), 1e-5);
	float f = 1.0 - lh;
	SPECULAR_LIGHT += LIGHT_COLOR * (n * k * k / PI * V * (v_f0 + (1.0 - v_f0) * f * f * f * f * f)) * SPECULAR_AMOUNT * ATTENUATION;
}
