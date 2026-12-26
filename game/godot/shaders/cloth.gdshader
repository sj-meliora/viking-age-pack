// 식구의 옷 (#45, #55). 엔진의 기본 재질과 같지만, 옷깃과 소맷부리의 안쪽 면이 다르다. 안쪽 면은 아래를 보아서 하늘빛을 거의
// 받지 못하고, 목 뒤에 새까만 구멍처럼 보였다. 실제로는 살과 천에 되비친 빛이 든다. 그래서 안쪽 면은 위에서 드는 하늘빛의 일부로 밝힌다.
shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx;

uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable; // 초록: 거칠기, 파랑: 쇠붙이(브로치)
uniform float fill = 0.0;                            // 볕 든 땅에서 되비친 빛 (people.gd가 때마다 넣는다)
uniform vec3 fill_color = vec3(1.0, 0.86, 0.66);
uniform vec2 bounce = vec2(0.25, 0.0);               // 되비친 빛에서 천의 색을 띠는 몫과, 잔털이 흩는 몫. 짙은 남색과 포도주색은 앞의 몫만으로는 해를 등지면 새까맣다 (주인공의 튜닉과 같은 까닭, hero.gd)
uniform vec3 fuzz = vec3(0.28, 0.25, 0.215);
uniform vec3 sunward = vec3(0.0);                    // 해가 있는 쪽 (people.gd)
uniform vec2 away = vec2(1.0);                       // 해를 등진 면에서 bounce의 두 몫에 곱하는 값. 볕이 드는 앞쪽의 색은 그대로 두고 뒤쪽만 밝힌다
uniform sampler2D weave : filter_linear_mipmap_anisotropic, repeat_enable; // 옷감의 올 (pipeline/people/weave.py). 둘째 무늬 좌표가 0인 곳(쇠붙이, 띠)에는 겹치지 않는다
uniform float weave_amount = 0.0;
uniform float inside = 0.42;                         // 안쪽 면에 드는 빛의 몫

void fragment() {
	vec3 o = texture(orm, UV).rgb;
	vec3 d = weave_amount > 0.0 ? texture(weave, UV2).rgb : vec3(0.5);
	float on = weave_amount * step(0.5, UV2.x);
	ALBEDO = texture(tex, UV).rgb * mix(1.0, d.r * 2.0, on);
	ROUGHNESS = o.g;
	METALLIC = o.b;
	SPECULAR = 0.16;
	vec2 b = bounce * mix(vec2(1.0), away, 1.0 - smoothstep(-0.55, 0.15, dot((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz, sunward)));
	EMISSION = (ALBEDO * b.x + fuzz * b.y) * fill_color * fill;
	if (FRONT_FACING) {
		NORMAL_MAP = texture(normal_tex, UV).rgb + vec3((d.gb - 0.5) * on, 0.0);
	} else {
		NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(0.0, 1.6, 0.0, 0.0)).xyz);
		AO = inside;
		METALLIC = 0.0;
	}
}
