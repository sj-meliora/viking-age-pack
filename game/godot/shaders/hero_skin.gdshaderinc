// 주인공의 살. 엔진의 기본 재질과 같은 빛을 쓰고, 아래를 보는 살(턱 밑, 코 밑, 팔의 아랫면)만 다르게 그린다 (Claude가 정한 결정).
// 그림의 턱 밑에는 스튜디오의 그늘이 이미 그려져 있다. 게임의 하늘은 아래쪽이 어둡고 구석 그늘(SSAO)까지 겹쳐서, 폰의 사진에서 턱 밑의 색이
// 0, 0, 0으로 잘렸다 (사용자의 판정 2026-12-26 "몇몇 동작에서 목 쪽이 시커멓게 변해"). 실제로는 볕 든 땅과 옷에서 되비친 빛이 든다.
// hero_skin.gdshader와, 살의 빛 번짐을 켠 hero_skin_sss.gdshader가 함께 쓴다

uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float fill = 0.0;                            // 땅에서 되비친 빛 (hero.gd의 set_bounce)
uniform vec3 fill_color = vec3(1.0, 0.86, 0.72);
uniform float under = 1.0;                           // 아래를 보는 살에 더하는 정도. 0이면 고치기 전과 같다
uniform vec2 lit = vec2(0.17, 0.6);                  // 그림에 든 그늘을 걷는 밝기의 기준과 세기
uniform float reach = 3.2;                           // 아래를 보는 살이 되받는 빛의 배율

uniform vec2 tan = vec2(0.19, 0.25);                 // 이보다 밝은 살의 밝기를 이 몫만 남긴다. 그림의 손은 얼굴보다 희어서 볕에서 하얗게 떴다 (독립 평가)
uniform vec3 tan_color = vec3(1.0, 0.89, 0.77);      // 낮춘 만큼 볕에 그을린 빛깔로 옮긴다

void fragment() {
	vec3 c = texture(tex, UV).rgb;
	float down = smoothstep(-0.10, 0.70, -(INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y) * under;
	c *= mix(1.0, pow(clamp(dot(c, vec3(0.2126, 0.7152, 0.0722)) / lit.x, 0.06, 1.0), -lit.y), down);
	float l = max(dot(c, vec3(0.2126, 0.7152, 0.0722)), 1e-4);
	float over = max(l - tan.x, 0.0);
	c *= (1.0 - over * (1.0 - tan.y) / l) * mix(vec3(1.0), tan_color, smoothstep(0.0, 0.25, over));
	ALBEDO = c;
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	ROUGHNESS = 0.62;
	SPECULAR = mix(0.42, 0.20, down);
	RIM = 0.18 * (1.0 - down);
	RIM_TINT = 0.6;
	EMISSION = c * fill_color * fill * under * mix(0.5, reach, down);
#ifdef SSS
	SSS_STRENGTH = 0.22;
#endif
}
