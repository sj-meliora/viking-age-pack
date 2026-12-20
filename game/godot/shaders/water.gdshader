// 피요르드의 물: 바람이 약한 날의 잔물결. 흐린 하늘과 건너편의 산을 비추고, 물가에서는 얕아져 자갈이 비친다.
// - 얕은 정도는 pipeline/terrain/bake.py가 구운 물의 깊이(depth_tex, 0~depth_max m)로 정한다. 화면의 깊이 버퍼를
//   읽지 않아서 폰에서도 가볍다.
// - 비친 빛이 산등성이(skyline: 집 앞바다에서 본 방위각 1도마다의 높이각)보다 낮으면 산이 비치고, 높으면 하늘이
//   비친다. 하늘과 산 모두 색을 직접 더해서 그린다. 엔진의 반사(하늘의 큐브맵)는 눈에 보이는 하늘보다 밝아서
//   (shaders/sky.gdshader), 물이 하늘보다 하얗게 보였다. 그래서 하늘의 식을 여기서 같은 값으로 되풀이한다.
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D depth_tex : repeat_disable, filter_linear;
uniform vec4 depth_rect = vec4(-72.0, -70.0, 144.0, 120.0);
uniform float depth_max = 8.0;
uniform sampler2D skyline : repeat_enable, filter_linear;
uniform sampler2D ripple : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;

uniform vec3 deep : source_color = vec3(0.035, 0.055, 0.060);
uniform vec3 shallow : source_color = vec3(0.16, 0.17, 0.13);
// 물에 비친 산: 아래는 숲, 위는 벼랑, 꼭대기는 눈. 건너편 벽까지의 안개를 반쯤 섞은 색이다.
uniform vec3 mount_low : source_color = vec3(0.13, 0.16, 0.13);
uniform vec3 mount_high : source_color = vec3(0.30, 0.32, 0.34);
uniform vec3 mount_fog : source_color = vec3(0.60, 0.64, 0.68);
uniform float ripple_strength = 0.06;
// 비친 하늘: shaders/sky.gdshader와 같은 값 (world.gd가 넣는다)
uniform vec3 sky_top : source_color = vec3(0.58, 0.64, 0.73);
uniform vec3 sky_horizon : source_color = vec3(0.80, 0.84, 0.89);
uniform float sky_curve = 0.18;
uniform sampler2D sky_cover : filter_linear, source_color, hint_default_black;
uniform float sky_view_energy = 1.0;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = wpos.xz;
	float cam_d = distance(CAMERA_POSITION_WORLD, wpos);
	// 잔물결: 두 방향으로 흐르는 노멀 그림. 멀수록 약하게 해서 먼 물이 반짝이며 떨지 않게 한다.
	vec2 r1 = texture(ripple, p * 0.11 + vec2(TIME * 0.012, TIME * 0.007)).xy * 2.0 - 1.0;
	vec2 r2 = texture(ripple, p * 0.043 + vec2(-TIME * 0.006, TIME * 0.010)).xy * 2.0 - 1.0;
	float gust = smoothstep(0.35, 0.75, texture(noise_a, p * 0.004 + vec2(TIME * 0.002, 0.0)).r);
	float k = ripple_strength * mix(0.6, 1.4, gust) / (1.0 + cam_d * 0.012);
	vec2 rr = (r1 * 0.6 + r2 * 0.4) * k;
	vec3 nw = normalize(vec3(rr.x, 1.0, rr.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	vec3 rf = reflect(-v, nw);
	float fres = 0.02 + 0.98 * pow(1.0 - clamp(dot(nw, v), 0.0, 1.0), 5.0);

	// 비친 빛이 산에 막히는지: 방위각의 산등성이 높이각보다 낮으면 산이다
	float az = atan(rf.z, rf.x); // 게임의 x에서 z로 잰 각
	float el = asin(clamp(rf.y, -1.0, 1.0));
	float ridge = texture(skyline, vec2(fract(az / 6.2831853 + 1.0), 0.5)).r;
	float mount = 1.0 - smoothstep(ridge - 0.012, ridge + 0.004, el);
	float up = clamp(el / max(ridge, 0.02), 0.0, 1.0);
	vec3 mcol = mix(mount_low, mount_high, smoothstep(0.35, 0.95, up));
	mcol = mix(mcol, mount_fog, 0.45);

	// 얕은 물: 자갈이 비치고, 물가에서 거의 투명해진다
	vec2 duv = (p - depth_rect.xy) / depth_rect.zw;
	float depth = depth_max;
	if (duv.x > 0.0 && duv.y > 0.0 && duv.x < 1.0 && duv.y < 1.0) depth = texture(depth_tex, duv).r * depth_max;
	float sh = 1.0 - smoothstep(0.0, 2.5, depth);
	ALBEDO = mix(deep, shallow, sh);
	float a = mix(0.97, 0.18, 1.0 - smoothstep(0.0, 0.9, depth));
	ALPHA = mix(a, 1.0, fres * 0.85);
	ROUGHNESS = 0.06;
	METALLIC = 0.0;
	// 비친 하늘: 높이각으로 지평선과 꼭대기의 색을 섞고 구름을 더한다 (하늘 셰이더와 같은 식)
	float c = clamp(el / 1.5707963, 0.0, 1.0);
	vec3 scol = mix(sky_horizon, sky_top, clamp(1.0 - pow(1.0 - c, 1.0 / sky_curve), 0.0, 1.0));
	vec2 suv = vec2(atan(rf.x, -rf.z), acos(clamp(rf.y, -1.0, 1.0)));
	if (suv.x < 0.0) suv.x += 6.2831853;
	vec4 cover = texture(sky_cover, suv / vec2(6.2831853, 3.1415927));
	scol = (scol + cover.rgb * cover.a) * sky_view_energy;
	SPECULAR = 0.0;
	EMISSION = mix(scol, mcol, mount) * fres;
	// 물가의 잔잔한 물결선
	float lap = (1.0 - smoothstep(0.0, 0.08, depth)) * (0.5 + 0.5 * sin(TIME * 1.3 + p.x * 0.7 + p.y * 0.4));
	ALBEDO = mix(ALBEDO, vec3(0.5, 0.52, 0.5), lap * 0.25);
}
