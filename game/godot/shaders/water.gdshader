// 피요르드의 물: 바람이 약한 날의 잔물결. 하늘과 건너편의 산을 비추고, 해가 비친 자리가 반짝이며, 물가에서는
// 얕아져 자갈이 비치고 흰 물거품이 밀려왔다 빠진다.
// - 비친 하늘과 산: 평면 반사. world.gd가 물의 면에 대칭인 자리의 반사 카메라로 땅과 폭포, 하늘을 따로 그리고
//   (refl_tex, 빛의 세기 그대로), 이 셰이더는 물의 한 점을 그 카메라에 투영한 자리를 읽는다. 잔물결은 읽는 자리를
//   흔들어서 비친 산이 일렁이게 한다. 반사의 세기는 물의 프레넬(정면에서 2%, 비스듬할수록 강해짐)이다.
// - 해의 반짝임은 잔물결의 기울기로 직접 계산한다. 엔진의 하늘 반사는 끈다(SPECULAR 0): 비친 하늘이 두 번 더해지지 않게.
// - 얕은 정도는 pipeline/terrain/bake.py가 구운 물의 깊이(depth_tex, 0~depth_max m)로 정한다. 화면의 깊이 버퍼를
//   읽지 않아서 폰에서도 가볍다.
// (Claude가 정한 결정, game/README.md)
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D depth_tex : repeat_disable, filter_linear;
uniform vec4 depth_rect = vec4(-72.0, -70.0, 144.0, 120.0);
uniform float depth_max = 8.0;
uniform sampler2D ripple : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;

uniform vec3 deep : source_color = vec3(0.020, 0.045, 0.055);
uniform vec3 shallow : source_color = vec3(0.17, 0.19, 0.15);
uniform float ripple_strength = 0.055;
uniform float debug_mirror = 0.0; // 시험용: 1이면 물을 거울로 그려서 비친 것만 본다
uniform sampler2D refl_tex : filter_linear, repeat_disable;
uniform mat4 refl_vp;
uniform float refl_on = 0.0;
uniform float refl_wobble = 0.35; // 잔물결이 비친 그림을 흔드는 정도
global uniform vec3 sun_dir;
uniform vec3 sun_col = vec3(1.0, 0.94, 0.84);
uniform float sun_glint = 6.0;
uniform vec3 wf_base = vec3(0.0, -100.0, 0.0); // 폭포가 떨어지는 자리: 둘레에 거품과 물결이 인다

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = wpos.xz;
	float cam_d = distance(CAMERA_POSITION_WORLD, wpos);
	// 잔물결: 두 방향으로 흐르는 노멀 그림과 바람이 지나가는 얼룩. 멀수록 약하게 해서 먼 물이 떨지 않게 한다.
	vec2 r1 = texture(ripple, p * 0.11 + vec2(TIME * 0.012, TIME * 0.007)).xy * 2.0 - 1.0;
	vec2 r2 = texture(ripple, p * 0.043 + vec2(-TIME * 0.006, TIME * 0.010)).xy * 2.0 - 1.0;
	vec2 r3 = texture(ripple, p * 0.013 + vec2(TIME * 0.003, -TIME * 0.002)).xy * 2.0 - 1.0;
	float gust = smoothstep(0.30, 0.80, texture(noise_a, p * 0.003 + vec2(TIME * 0.0025, TIME * 0.001)).r);
	float k = ripple_strength * mix(0.45, 1.6, gust) / (1.0 + cam_d * 0.010);
	vec2 rr = (r1 * 0.5 + r2 * 0.35 + r3 * 0.35) * k;
	vec3 nw = normalize(vec3(rr.x, 1.0, rr.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	float fres = 0.02 + 0.98 * pow(1.0 - clamp(dot(nw, v), 0.0, 1.0), 5.0);

	// 얕은 물: 자갈이 비치고, 물가에서 거의 투명해진다
	vec2 duv = (p - depth_rect.xy) / depth_rect.zw;
	float depth = depth_max;
	if (duv.x > 0.0 && duv.y > 0.0 && duv.x < 1.0 && duv.y < 1.0) depth = texture(depth_tex, duv).r * depth_max;
	float sh = 1.0 - smoothstep(0.0, 2.5, depth);
	vec3 body = mix(deep, shallow, sh);
	float a = mix(0.97, 0.15, 1.0 - smoothstep(0.0, 0.9, depth));

	// 물가의 물거품: 물결이 밀려와 얕은 띠를 덮었다 빠진다
	float swash = 0.5 + 0.5 * sin(TIME * 0.9 + p.x * 0.35 + p.y * 0.22 + texture(noise_a, p * 0.05).r * 6.0);
	float edge = smoothstep(0.03 + swash * 0.09, 0.0, depth);
	float lace = texture(noise_b, p * 0.35 + vec2(TIME * 0.02, 0.0)).r * 0.7 + texture(noise_b, p * 1.3 - vec2(0.0, TIME * 0.03)).r * 0.4;
	float foam = edge * smoothstep(0.55, 0.8, lace + edge * 0.25) * 0.85;
	if (wf_base.y > -50.0) {
		float wd = length(p - wf_base.xz);
		float churn = 1.0 - smoothstep(6.0, 34.0 + lace * 10.0, wd);
		foam = max(foam, churn * smoothstep(0.35, 0.7, lace + churn * 0.3) * 0.8);
	}

	// 비친 산과 하늘
	vec3 refl = vec3(0.0);
	if (refl_on > 0.5) {
		vec4 cp = refl_vp * vec4(wpos, 1.0);
		vec2 ruv = cp.xy / cp.w * 0.5 + 0.5;
		ruv.y = 1.0 - ruv.y;
		// 멀리서는 한 화소에 잔물결이 여럿 들어서, 그대로 흔들면 비친 그림이 모자이크처럼 깨진다. 그래서 멀수록 덜
		// 흔들고, 실제 물처럼 세로로 늘어진 결이 되게 위아래로 세 번 읽어 섞는다.
		float far_w = 1.0 - smoothstep(40.0, 350.0, cam_d) * 0.75;
		ruv += nw.xz * refl_wobble * vec2(0.45, 1.3) * far_w;
		vec2 st = vec2(0.0, 0.0035 + 0.004 * gust);
		refl = texture(refl_tex, clamp(ruv, vec2(0.001), vec2(0.999))).rgb * 0.5
			+ texture(refl_tex, clamp(ruv + st, vec2(0.001), vec2(0.999))).rgb * 0.25
			+ texture(refl_tex, clamp(ruv - st, vec2(0.001), vec2(0.999))).rgb * 0.25;
	}
	// 해의 반짝임: 잔물결이 해를 비추는 자리
	vec3 hv = normalize(normalize(sun_dir) + v);
	float glint = pow(max(dot(nw, hv), 0.0), 900.0) * sun_glint * (0.4 + gust);

	float rf = fres * (1.0 - foam);
	ALBEDO = mix(body * (1.0 - rf * refl_on), vec3(0.70, 0.73, 0.72), foam);
	EMISSION = (refl * rf + sun_col * glint * (1.0 - foam)) * refl_on;
	ALPHA = clamp(mix(a, 1.0, fres * 0.85) + foam * 0.8, 0.0, 1.0);
	// 가까운 물은 거울처럼 매끈하고, 먼 물은 잔물결이 겹쳐 반사가 조금 흐려진다
	ROUGHNESS = mix(0.03, 0.10, smoothstep(30.0, 900.0, cam_d)) + foam * 0.7;
	METALLIC = 0.0;
	SPECULAR = mix(mix(0.35, 0.1, foam), 0.0, refl_on);
	if (debug_mirror > 0.5) { ALBEDO = vec3(0.0); EMISSION = refl; ROUGHNESS = 1.0; SPECULAR = 0.0; ALPHA = 1.0; }
}
