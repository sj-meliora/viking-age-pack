// 피요르드의 물: 바람이 피요르드를 따라 약하게 부는 날(초속 2~3 m)의 잔물결. 하늘과 건너편의 산을 물결에 부서뜨려 비추고,
// 바람이 센 거친 얼룩과 잔잔한 면이 함께 흘러간다. 물은 탁해서 물가의 얕은 곳에서만 자갈이 흐리게 비치고, 흰 물거품이
// 밀려왔다 빠진다.
// - 잔물결: tools/make_waves.py가 물결의 스펙트럼으로 구운 기울기 그림(waves)을 두 크기로 서로 다른 방향과 빠르기로
//   흘려 겹친다. 기울기의 RMS(slope_rms)는 이 바람에서 잰 물결의 기울기(Cox–Munk)에 맞췄다.
// - 비친 하늘과 산: 평면 반사. world.gd가 물의 면에 대칭인 자리의 반사 카메라로 땅과 폭포, 하늘을 따로 그린다(refl_tex,
//   빛의 세기 그대로). 이 셰이더는 물결에 기운 면에서 반사된 방향으로 refl_dist만큼 간 점을 그 카메라에 투영해 읽는다.
//   화소보다 작은 물결은 반사된 방향을 흩뜨리므로, 그 기울기만큼 비친 그림을 위아래로 흐린다. 그래서 가까운 물은 물결에
//   부서져 비치고, 먼 물은 길게 흐려져 비친다. 숲처럼 잔무늬가 깜박이는 것도 물에서는 흐려진다.
//   흐림은 반사 그림의 수평선을 넘지 않는다: 넘으면 반사 카메라가 물 밑에서 본 땅을 읽어 먼 물이 잿빛 띠가 된다.
// - 해의 반짝임은 물결의 기울기로 직접 계산한다. 엔진의 하늘 반사는 끈다(SPECULAR 0): 비친 하늘이 두 번 더해지지 않게.
// - 얕은 정도는 pipeline/terrain/bake.py가 구운 물의 깊이(depth_tex, 0~depth_max m)로 정한다. 화면의 깊이 버퍼를
//   읽지 않아서 폰에서도 가볍다.
// (Claude가 정한 결정, game/README.md)
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D depth_tex : repeat_disable, filter_linear;
uniform vec4 depth_rect = vec4(-72.0, -70.0, 144.0, 120.0);
uniform float depth_max = 8.0;
// R, G: 기울기 (0.5가 0, 0과 1이 RMS의 ±4배). 비스듬히 본 물에서 한쪽만 선명하게 읽지 않도록(비등방성 필터를 쓰지 않는다)
// 화소가 덮는 넓이 전체로 밉맵을 고른다: 화소보다 고운 물결이 남으면 카메라가 움직일 때 반짝이처럼 깜박인다.
uniform sampler2D waves : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;

// 물속에서 되돌아 나오는 빛: 처음 값(0.016, 0.040, 0.044)은 거의 검어서, 선착장에서 발밑의 물을 내려다보면 검은 판에 하늘이 비친
// 자리만 흰 페인트 조각처럼 떠 보였다. 물빛을 밝혀 그 대비를 줄인다. 비친 그림을 바꾸지 않으므로 떨림은 늘지 않는다 (#29)
uniform vec3 deep : source_color = vec3(0.075, 0.150, 0.165);
uniform vec3 shallow : source_color = vec3(0.235, 0.270, 0.215); // 얕은 물: 자갈 위의 올리브빛
uniform float body_gain = 1.0;    // 물속에서 되돌아 나오는 빛의 배율 (은빛 물의 시험 값 2.0)
global uniform vec4 sky_night;    // z: 오로라의 세기 (#41)
uniform vec2 aurora_floor = vec2(0.05, 0.70); // 오로라가 뜬 밤에 비친 그림을 덧보태는 몫 (둘레, 초록빛이 어린 자리). 실제의 비율(내려다볼 때 2%)로는 검은 물에 오로라가 어리지 않는다
uniform float sheen_k = 0.3;      // 바람이 거친 물이 하늘을 넓게 비추는 몫. 가까운 물까지 넣고 빨리 흘리면 비친 모양의 떨림이 0.015에서 0.85 화소로 커진다. 그래서 먼 물에만 넣고 거의 세워 둔다 (#29)
// 잔물결의 밝기 (#29, Claude가 정한 결정): 이쪽으로 기운 면은 물속의 빛을, 저쪽으로 누운 면은 하늘을 더 보인다. 그 차이를 하늘의
// 평균색으로만 더해서, 비친 그림의 자리는 옮기지 않는다. 보이는 잔물결(nw)로 정하면 폭포 쪽의 가장자리 떨림이 0에서 0.53 화소로
// 늘었다. 비친 그림을 미는 느린 물결(d1, d2)로 정하면 떨림이 그대로다(폭포 쪽 0, 해 쪽 0.48에서 0.39 화소).
uniform float ripple_k = 2.0;
// 가까운 물의 고운 잔물결 (#29, Claude가 정한 결정): 위의 밝기를 파장 55 cm까지만 읽어서, 선착장에서 내려다본 물이 문지른 듯 흐렸다.
// 가까이에서만 더 고운 단계(파장 약 11 cm)까지 읽되, 비친 그림을 미는 물결보다도 느리게(초속 약 6 cm) 흘린다. 가장 고운 물결도 한
// 자리를 1초에 0.6번쯤 지나가서, 눈에 떨림으로 보이는 빠르기(1.5 Hz)에 닿지 않는다. 비친 그림의 자리는 옮기지 않는다.
uniform float fine_k = 1.0;       // 고운 잔물결의 몫 (0이면 전과 같다)
uniform float fine_gain = 1.3;    // 고운 잔물결의 밝기 배율
uniform float fine_time = 0.6;    // 비친 그림을 미는 물결에 더해 흐르는 빠르기의 배율
uniform float fine_lod1 = 1.6;    // 9 m 그림에서 읽는 가장 고운 단계
uniform float fine_lod2 = 0.4;    // 23 m 그림에서 읽는 가장 고운 단계
uniform float fine_soft = 1.6;    // 화소보다 이만큼(밉맵 단계) 굵은 물결까지만 읽는다. 키우면 시야를 돌릴 때 덜 반짝인다
uniform float fine_far = 0.14;    // 화소가 덮는 물이 이만큼(m) 커지면 고운 잔물결을 읽지 않는다
uniform float lane_drift = 0.03;  // 바람결이 흘러가는 빠르기 (m/s)
uniform float lane_from = 10.0;  // 이 거리(m)부터 바람결이 보인다. 0이면 화소의 크기로 정한다
uniform float lane_size = 1.8;   // 60 m 앞에서 바람결 하나의 크기 (m)
uniform float lane_pow = 1.4;    // 바람결의 크기가 거리를 따라 커지는 정도. 비스듬히 보는 물은 깊이가 거리의 제곱으로 눌려서 1보다 크게 둔다
uniform float lane_min = -0.7; // 가까운 쪽에서 더 잘아지지 않는 한도: 42 m 안에서는 크기가 1.1 m로 그대로다. 더 잘게 하면 달릴 때 자글거린다
uniform float lane_big = 0.35;   // 수십 m짜리 넓은 바람 자국의 몫
uniform float lane_mid = 0.55;   // 바람결의 평균
uniform float lane_amp = 1.8;    // 바람결의 진하기
uniform vec3 sheen_col = vec3(0.35, 0.42, 0.50); // 거친 물에 비치는 하늘의 평균 빛 (선형, world.gd가 날씨마다 넣는다)
uniform float slope_rms = 0.11;   // 물결의 기울기 RMS (초속 2~3 m의 바람)
uniform float wave_bias = 2.0;    // 물결 그림을 이만큼(두 단계) 흐린 밉맵에서 읽는다
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/haze.gdshaderinc"
#include "res://shaders/mountain_shade.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
uniform vec3 ice_col : source_color = vec3(0.66, 0.72, 0.76); // 물가의 얇은 얼음 (#33)
global uniform vec3 hero_pos;
global uniform float hero_wake;   // 물속을 걷는 정도 (0~1, main.gd)
global uniform float fsr_bias;    // FSR이 낮춘 밉맵의 치우침을 되돌린다 (main.gd)
// 배 하나가 물과 만나는 선 (#60, Claude가 정한 결정). 배의 크기를 값으로 받아서 다른 배에도 쓴다. yard.gd의 rock()이 넣는다
uniform vec4 hull_pos = vec4(0.0, 0.0, 0.0, 1.0); // 가운데의 x, z와 뱃머리 방향의 sin, cos
uniform vec4 hull_dim = vec4(0.0); // 물선의 반길이, 반폭(m), 빠르기(m/s), 거품이 뒤로 흐른 거리(m). 반길이가 0이면 배가 없다
uniform vec3 hull_tilt = vec3(0.0); // 기운 배가 잠긴 깊이: 옆으로 1 m마다, 앞뒤로 1 m마다, 가운데 (m)
uniform vec4 hull_side = vec4(1.165, 1.20, 0.45, 0.55); // 뱃전의 길이와 폭이 물선의 몇 배인지, 가운데 뱃전의 높이(m), 양 끝에서 더 높은 만큼(m)
uniform vec3 hull_man = vec3(0.0);  // 배에 앉은 사람의 자리(옆, 앞뒤)와, 사람이 탔는지(1)
uniform float hull_near = 1.0;     // 0이면 배의 비친 모양도 먼 산처럼 읽는다 (견주기용)
uniform float hull_shade = 0.62;   // 뱃전에 붙은 물에서 덜어내는 빛의 몫
uniform float hull_foam = 0.40;    // 달리는 배의 이물 둘레에 이는 거품의 진하기. 멈춘 배에는 이것의 1/4만 남긴다
uniform float hull_line = 0.045;   // 그 거품의 폭 (m)
// 배의 항적과 노의 소용돌이 (#61, wake.gd): R 솟은 높이(0.1 m가 1), G 거품, B 잔물결이 죽은 몫
uniform sampler2D wake_tex : filter_linear, repeat_disable;
uniform vec4 wake_box = vec4(0.0);  // 그림의 가운데 x, z, 1/폭, 자취가 있는지(1)
uniform float wake_k = 2.2;         // 항적의 물결의 세기 (0이면 끈다)
uniform float wake_push = 0.35;     // 항적의 물결이 비친 그림을 미는 몫
uniform float wake_foam = 0.55;     // 항적의 거품의 진하기
// 낚싯줄과 물고기가 물을 건드린 자리에서 퍼지는 고리 (#62, Claude가 정한 결정). 항적의 그림은 화소가 7.5 cm라 잔 고리를 담지 못해서 식으로 그린다
uniform vec4 drop[8];               // 자리 x, z, 지난 시간(초), 세기
uniform float shade_wave = 3.0;       // 배의 그림자를 읽는 자리를 물결의 기울기 1마다 옮기는 거리 (m). 0이면 그대로 읽는다
uniform int drops = 0;              // 고리의 수. 0이면 셈하지 않는다
uniform float clear_depth = 0.5; // 시선이 닿는 바닥이 이 깊이(m)일 때 바닥이 63% 가려진다
uniform float swash_h = 0.055;     // terrain.gdshader의 swash_h, swash_t와 같은 값
uniform float swash_t = 5.6;
uniform float swash_k = 0.92;      // 밀려온 물결이 덮은 동안 물의 판의 가장자리에서 지우는 거품의 몫 (0이면 전과 같다)
uniform float edge_alpha = 0.36;  // 물가의 가장 얕은 물도 이만큼은 덮는다
uniform float refl_dist = 450.0;  // 반사된 방향으로 이만큼(m) 간 점을 읽는다 (건너편 벽까지의 거리쯤)
uniform float debug_mirror = 0.0; // 시험용: 1이면 물을 거울로 그려서 비친 것만 본다
uniform float foam_k = 1.0;       // 시험용: 물거품의 세기 (0이면 끈다)
uniform float refl_min = 0.003;   // 비친 그림을 위아래로 흐리는 폭의 아래 끝 (반사 그림의 세로 길이에 대한 비율)
uniform float wave_near = 0.0;    // 시험용: 가까운 물은 물결 그림을 이만큼 더 흐린 밉맵에서 읽는다 (화소가 덮는 물이 5 cm에서 60 cm로 커지며 0이 된다). 1이면 떨림이 줄지만 비친 폭포가 끈 같은 실선이 되어 쓰지 않는다 (#27)
uniform float foam_patch = 1.0;  // 물가의 거품을 군데군데 모으는 몫 (#31)
uniform vec3 foam_col : source_color = vec3(0.72, 0.74, 0.73); // 물거품의 빛 (#31: 0.70 선형(밝은 흰빛)에서 낮췄다)
uniform float foam_net = 1.0;    // 거품을 방울이 엮인 그물(waves.png의 B)로 그린다 (0이면 전의 납작한 흰 조각)
uniform float foam_dens = 0.72;   // 가장 짙은 거품이 물을 덮는 몫
uniform float foam_soft = 0.15;   // 물거품의 가장자리를 이만큼 넓게 흐린다 (#27)
uniform float wave_time = 1.0;    // 시험용: 물결이 흐르는 빠르기의 배율 (0이면 물결이 멈춘다)
// 비친 그림의 좌우 떨림 (#27 셋째 판, Claude가 정한 결정): 사용자는 "물에 비친 모양이 잘게 떨리는 거야. 좌우로 떨리는
// 것으로 보이고"라고 했다. 비친 그림을 미는 물결(면의 기울기)이 보이는 잔물결과 같은 빠르기로 흘러서, 비친 폭포와 산의
// 가장자리가 1초에 여러 번 2~3 화소씩 좌우로 오갔다. 그래서 비친 그림과 프레넬은 따로 읽은 느린 물결(nr)로 정하고,
// 면의 빛과 해의 반짝임은 지금의 잔물결(nw)을 그대로 쓴다.
// - wave_speed: 모든 물결이 흐르는 빠르기의 배율. 남은 떨림의 대부분은 해의 반짝임과 얕은 물의 잔물결이 원래 빠르기로
//   흐르는 몫이었다(반짝임을 끄면 해 쪽을 볼 때의 떨림 지도가 0.051에서 0.038로 줄었다). 0.6이면 반짝임을 그대로 두고도
//   0.040이 된다. 바람이 막힌 피요르드 안쪽의 잔물결은 느리게 밀려간다.
// - disp_time: 비친 그림을 미는 물결이 wave_speed에 더해 흐르는 빠르기의 배율. 0.5(원래의 0.3배)이면 가장자리의 떨림
//   (1.5 Hz 위)이 폰 조건에서 발밑을 볼 때 1.37에서 0.35 화소, 폭포 쪽을 볼 때 0.29에서 0.03 화소로 줄었다
//   (물결을 멈춘 판은 0.13, 0.00 화소).
// - disp_lod1, disp_lod2: 비친 그림을 미는 물결의 가장 고운 밉맵 단계(파장 약 55 cm). 이보다 고운 물결은 비친 그림을 흔들지
//   않고 흐리게만 한다. 이것만으로는 떨림이 거의 줄지 않았다(0.71에서 0.66 화소, 블록 추적).
// 바람이 센 날 (#63). 값은 swell.gd가 넣고, 배의 흔들림도 같은 물결을 읽는다
uniform float chop = 0.0;            // 바람의 세기 (0이면 잔잔한 날)
uniform vec4 swell[5];               // 물결마다: 파수 x, z, 위상, 진폭(m)
uniform float chop_rough = 0.75;     // 바람이 셀 때 잔물결이 거칠어지는 몫
uniform float swell_mirror = 0.55;   // 이 물결의 기울기가 비친 그림을 미는 몫
uniform float wave_speed = 0.6;
uniform float disp_time = 0.5;
uniform float disp_lod1 = 4.0;
uniform float disp_lod2 = 2.6;
uniform float disp_amp = 0.45;    // 비친 그림을 미는 물결의 기울기에 곱한다. 덜어낸 몫은 흐림으로 되돌린다 (#29)
uniform float refl_knee = 0.10;   // 비친 빛이 이보다 밝은 몫을 눌러 담는다: 물결의 등성이마다 하늘이 흰 종잇조각처럼 뜨지 않게 한다 (0이면 끈다, #29)
uniform float near_blur = 1.0;    // 물결 그림을 흐려 읽느라(wave_bias) 빠진 기울기를 비친 그림의 흐림으로 되돌리는 몫. 가까운 물에서 폭포가 흰 실선으로 떨리지 않게 한다 (#27, Claude가 정한 결정)
uniform float soft_far = 0.0;     // 시험용: 먼 물에서도 흐린 판을 섞는 몫. 1이면 먼 물에 산이 비치지 않아 납작한 회색 판이 되고, 깜박임은 줄지 않았다 (#27)
uniform float soft_on = 1.0;      // 1이면 비친 그림이 옆으로 넓게 흩어지는 곳(먼 물)에서 흐린 판(refl_soft)을 섞는다 (#27, Claude가 정한 결정)
uniform float res_ref = 1280.0;   // 화소의 크기를 이 가로 화소 수의 화면으로 환산해 물결을 읽는다 (0이면 환산하지 않는다). 시험한 화면의 폭이다 (#27)
uniform sampler2D refl_tex : filter_linear, repeat_disable;
uniform sampler2D refl_soft : filter_linear, repeat_disable; // refl_tex를 네 단계로 미리 흐려 모은 판 (refl_soft.gdshader)
uniform vec2 soft_px = vec2(0.003, 0.003); // 그 판의 화소 하나의 크기(uv). world.gd가 넣는다
uniform float soft_h = 0.025;     // 그 판의 오른쪽(옆으로도 넓게 흐린 판)의 가로 흐림(uv)
uniform float soft_w = 0.009375;  // 비친 그림이 옆으로 이만큼 흩어지는 물부터 옆으로 넓게 흐린 판만 읽는다(uv)
uniform mat4 refl_vp;
uniform float refl_on = 0.0;
global uniform vec3 sun_dir;
uniform vec3 sun_col = vec3(1.0, 0.94, 0.84);
uniform float sun_glint = 1.6;
uniform vec3 wf_base = vec3(0.0, -100.0, 0.0); // 폭포가 떨어지는 자리: 둘레에 거품과 물결이 인다

// 물의 점의 자리를 화소마다 시선과 물의 면(높이 0)이 만나는 점으로 직접 구한다 (#27 넷째 판, Claude가 정한 결정).
// 전에는 꼭짓점의 자리를 보간해 받았다(varying). 물은 한 변이 7,000 m인 판이라, 폰의 GPU(S24+)가 이 큰 삼각형 안의 자리를
// 거친 계단으로 보간했다. 그래서 비친 폭포와 물가의 거품이 화면에서 폭 10화소쯤의 네모 조각으로 깨졌고, 카메라를 돌리면
// 비친 모양이 이 계단을 넘을 때마다 좌우로 튀었다. 이 환경의 렌더러(lavapipe)는 정밀하게 보간해서 보이지 않았다.
// 시험용 debug_interp: 0보다 크면 그 계단을 흉내 낸다(시선 1 m마다의 자리를 이 간격으로 자른다. 폰의 사진에서 잰 값은 0.0066).
uniform float debug_interp = 0.0;

vec2 stair(vec2 v, float s) {
	return floor(v / s + 0.5) * s;
}

vec3 water_point(vec2 screen_uv, mat4 inv_proj, mat4 inv_view, vec3 cam) {
	vec4 q = inv_proj * vec4(screen_uv * 2.0 - 1.0, 0.5, 1.0);
	vec2 e = q.xy / -q.z; // 카메라 앞 1 m에서 본 화소의 자리
	vec3 d = inv_view[0].xyz * e.x + inv_view[1].xyz * e.y - inv_view[2].xyz;
	float inv_w = max(-d.y / cam.y, 1e-5);
	vec2 a = d.xz + cam.xz * inv_w;
	if (debug_interp > 0.0) {
		// GPU가 보간하는 값(자리/깊이)은 화면의 가로와 세로에 곧은 식이다. 가로 몫과 세로 몫을 따로 자르면 폰의 격자 무늬가 된다
		vec2 ax = inv_view[0].xz - cam.xz * inv_view[0].y / cam.y;
		vec2 ay = inv_view[1].xz - cam.xz * inv_view[1].y / cam.y;
		a = stair(ax * e.x, debug_interp) + stair(ay * e.y, debug_interp) - inv_view[2].xz + cam.xz * inv_view[2].y / cam.y;
	}
	return vec3(a.x / inv_w, 0.0, a.y / inv_w);
}

vec2 slope_at(sampler2D tex, vec2 uv, float bias) {
	return (texture(tex, uv, bias).rg * 2.0 - 1.0) * 4.0;
}

// 물결 그림을 lod 단계의 밉맵에서 읽을 때 그림에서 빠지는 기울기의 분산(밉맵 0 단계에 대한 몫).
// tools/make_waves.py가 만든 waves.png의 단계마다 남는 분산을 잰 값: 1, 0.960, 0.842, 0.612, 0.342, 0.116, 0.013, 0.001
float wave_lost(float lod) {
	float l = clamp(lod, 0.0, 7.0);
	float a = l < 1.0 ? mix(0.0, 0.040, l) : l < 2.0 ? mix(0.040, 0.158, l - 1.0) : l < 3.0 ? mix(0.158, 0.388, l - 2.0)
		: l < 4.0 ? mix(0.388, 0.658, l - 3.0) : l < 5.0 ? mix(0.658, 0.884, l - 4.0) : l < 6.0 ? mix(0.884, 0.987, l - 5.0)
		: mix(0.987, 0.999, l - 6.0);
	return a;
}

// 화소가 덮는 물결 그림의 넓이로 고르는 밉맵 단계(GPU가 고르는 것과 같은 셈)에 치우침을 더한다
float wave_lod(vec2 uv, float bias) {
	vec2 dx = dFdx(uv) * 512.0;
	vec2 dy = dFdy(uv) * 512.0;
	return log2(max(max(length(dx), length(dy)), 1e-6)) + bias;
}

vec3 refl_at(sampler2D tex, vec2 uv) {
	return texture(tex, clamp(uv, vec2(0.002), vec2(0.998))).rgb;
}

// 물의 점에서 dir 방향으로 refl_dist만큼 간 점이 반사 그림에 비치는 자리
vec2 refl_uv(vec3 from, vec3 dir) {
	vec4 cp = refl_vp * vec4(from + dir * refl_dist, 1.0);
	vec2 uv = cp.xy / cp.w * 0.5 + 0.5;
	return vec2(uv.x, 1.0 - uv.y);
}

// 반사 그림의 수평선(hy)을 넘지 않게 읽는다. up은 수평선에서 하늘 쪽의 방향(+1 또는 -1)이다.
vec3 refl_above(sampler2D tex, vec2 uv, float hy, float up) {
	if (up != 0.0) uv.y = hy + up * max((uv.y - hy) * up, 0.0);
	return refl_at(tex, uv);
}

// 미리 흐린 판의 k단계(0~3)를 읽는다. wide가 1이면 옆으로도 넓게 흐린 판이다
vec3 soft_at(vec2 uv, float k, float wide) {
	float n = exp2(3.0 - k);
	float x = wide > 0.5 ? 8.0 + uv.x : uv.x * 8.0;
	float x0 = wide > 0.5 ? 8.0 : 0.0, x1 = wide > 0.5 ? 9.0 : 8.0;
	float y0 = 16.0 - 2.0 * n;
	vec2 h = soft_px * 0.5;
	return texture(refl_soft, vec2(clamp(x / 9.0, x0 / 9.0 + h.x, x1 / 9.0 - h.x),
		clamp((y0 + clamp(uv.y, 0.0, 1.0) * n) / 15.0, y0 / 15.0 + h.y, (y0 + n) / 15.0 - h.y))).rgb;
}

// 비친 그림을 세로로 sv(uv, 표준 편차)만큼 흐리게 읽는다: 그 폭을 사이에 둔 두 단계를 분산이 맞게 섞는다
vec3 refl_blur(vec2 ruv, float sv, float hy, float up, float wide) {
	if (up != 0.0) ruv.y = hy + up * max((ruv.y - hy) * up, 0.0);
	float l = log2(max(sv, 1e-4) / 0.006);
	if (l < 0.0 && wide < 0.5) return mix(refl_at(refl_tex, ruv), soft_at(ruv, 0.0, 0.0), exp2(2.0 * l));
	l = clamp(l, 0.0, 3.0);
	float k = min(floor(l), 2.0);
	float w = (exp2(2.0 * (l - k)) - 1.0) / 3.0;
	return mix(soft_at(ruv, k, wide), soft_at(ruv, k + 1.0, wide), w);
}

// 물의 점 q(배의 좌표: 옆, 앞뒤)에서 수평으로 d 방향, 1 m마다 k m씩 오르는 반사된 빛이 배에 닿는 거리(x)와, 배를 비추는 몫(y).
// 배의 둘레는 활 모양의 원호 둘이 만난 꼴로 본다. 뱃전을 넘어간 빛은 앉은 사람에 닿을 때만
// 가까이 읽는다. 그 뒤의 하늘까지 가까이 읽으면, 산 사이의 밝은 하늘이 흩어지지 않은 네모로 비친다 (#60)
vec2 hull_hit(vec2 q, vec2 d, float k) {
	float ha = hull_dim.x * hull_side.x, hb = hull_dim.y * hull_side.y;
	float cr = (ha * ha + hb * hb) / (2.0 * hb), cx = cr - hb;
	float t0 = 0.0, t1 = 1e4;
	for (int i = 0; i < 2; i++) {
		vec2 o = vec2(q.x + (i == 0 ? cx : -cx), q.y);
		float b = dot(o, d), disc = b * b - dot(o, o) + cr * cr;
		if (disc <= 0.0) return vec2(0.0);
		t0 = max(t0, -b - sqrt(disc));
		t1 = min(t1, -b + sqrt(disc));
	}
	if (t1 <= t0) return vec2(0.0);
	vec2 m = hull_man.xy - q;
	float mid = clamp(dot(m, d), t0, t1);
	float man = hull_man.z * (1.0 - smoothstep(0.12, 0.30, abs(m.x * d.y - m.y * d.x))) * (1.0 - smoothstep(1.3, 1.7, k * mid));
	float ez = (q.y + d.y * t0) / ha;
	float on = 1.0 - smoothstep(-0.04, 0.04, k * t0 - hull_side.z - hull_side.w * ez * ez);
	return vec2(mix(mid, t0, on), smoothstep(0.0, 0.8, t1 - t0) * max(on, man));
}

void fragment() {
	vec3 wpos = water_point(SCREEN_UV, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX, CAMERA_POSITION_WORLD);
	vec2 p = wpos.xz;
	float t = TIME;
	float tw = t * wave_time * wave_speed;
	// 바람: 피요르드를 따라 서쪽에서 동쪽으로(세계의 +x). 물결 그림의 u가 바람 방향이다.
	// 두 크기의 물결을 서로 다른 방향과 빠르기로 흘려 겹친다. 그림을 두 단계 흐린 밉맵에서 읽는다(wave_bias): 고운 물결은
	// 반사를 읽는 자리를 프레임마다 크게 흔들어, 카메라가 움직일 때 비친 그림이 30 fps에서 반짝이처럼 깜박이기 때문이다
	// (한 단계에서는 물가로 달릴 때 깜박이는 화소가 두 배였다). 그보다 작은 물결은 아래의 흐림(unres)이 맡는다.
	// 물가에 바짝 붙으면 물결의 등성이에 걸린 밝은 띠(건너편의 폭포, 벽 위의 하늘)가 화소 하나 폭의 줄로 비쳐,
	// 서 있어도 프레임마다 건너뛰며 떨렸다 (#27). 그래서 흐린 밉맵에서 덜어낸 물결의 기울기(lost)를 비친 그림의 흐림으로
	// 되돌린다(near_blur): 물결의 모양은 그대로 두고, 그 물결이 비친 그림을 흩뜨리는 몫만 흐림으로 바꾼다.
	// (wave_near로 가까운 물결을 더 흐리게 읽으면 떨림은 줄지만 비친 폭포가 끈 같은 실선이 되어 쓰지 않는다.)
	// 화소의 크기는 가로 res_ref 화소의 화면으로 환산한다: 화소가 촘촘한 폰(가로 2340 화소 안팎)에서도 시험한 화면과
	// 같은 굵기의 물결을 읽게 한다. 환산하지 않으면 폰에서는 한 단계 고운 물결을 읽어 더 떨린다.
	float res_k = res_ref > 0.0 ? clamp(log2(VIEWPORT_SIZE.x / res_ref), -1.0, 2.0) : 0.0;
	vec2 fp = fwidth(p);
	float pix_m = max(fp.x, fp.y) * exp2(res_k);
	float near = wave_near * (1.0 - smoothstep(0.05, 0.6, pix_m));
	float wb = wave_bias + res_k + near;
	mat2 r2 = mat2(vec2(0.940, 0.342), vec2(-0.342, 0.940)); // 20도 돌린 물결
	vec2 u1 = p / 9.0 + vec2(tw * 0.040, 0.0);
	vec2 u2 = (r2 * p) / 23.0 + vec2(tw * 0.013, 0.31);
	vec2 s1 = slope_at(waves, u1, wb + fsr_bias);
	vec2 s2 = transpose(r2) * slope_at(waves, u2, wb + fsr_bias);
	float n1 = wave_lod(u1, res_k), n2 = wave_lod(u2, res_k);
	// 비친 그림을 흔드는 느린 물결: 위의 단계와 disp_lod 가운데 더 흐린 단계에서, disp_time배의 빠르기로 흐르게 읽는다
	float l1 = max(n1 + wave_bias + near, disp_lod1);
	float l2 = max(n2 + wave_bias + near, disp_lod2);
	vec2 u1d = p / 9.0 + vec2(tw * 0.040 * disp_time, 0.0);
	vec2 u2d = (r2 * p) / 23.0 + vec2(tw * 0.013 * disp_time, 0.31);
	vec2 d1 = (textureLod(waves, u1d, l1 + fsr_bias).rg * 2.0 - 1.0) * 4.0;
	vec2 d2 = transpose(r2) * (textureLod(waves, u2d, l2 + fsr_bias).rg * 2.0 - 1.0) * 4.0;
	// 물결 그림을 흐려 읽느라 빠진 기울기의 분산: 화소로는 담을 수 있었지만 떨림 때문에 덜어낸 몫. 비친 그림의 흐림으로 되돌린다
	float lost = 0.49 * max(wave_lost(l1) - wave_lost(n1), 0.0)
		+ 0.518 * max(wave_lost(l2) - wave_lost(n2), 0.0);
	// 바람결: 바람이 센 곳은 물결이 거칠어 어둡고, 잔잔한 곳은 매끈해 하늘을 또렷이 비춘다. 얼룩은 바람을 따라 흘러간다.
	float gust = smoothstep(0.30, 0.74, texture(noise_a, p * 0.0042 - vec2(t * 0.0021, t * 0.0004)).r * 0.75
		+ texture(noise_b, p * 0.0011 + vec2(t * 0.0003, 0.0)).r * 0.45);
	float wind = mix(0.30, 1.25, gust);
	// 바람이 센 날: 잔물결이 거칠어지고, 길이 3~9 m의 물결이 바람을 따라 지나간다. 얕은 물가는 그대로 둔다 (#63)
	vec2 swell_sl = vec2(0.0);
	float swell_lost = 0.0;
	if (chop > 0.002) {
		vec2 cuv = (p - depth_rect.xy) / depth_rect.zw;
		float cd = depth_max;
		if (cuv.x > 0.0 && cuv.y > 0.0 && cuv.x < 1.0 && cuv.y < 1.0) cd = texture(depth_tex, cuv).r * depth_max;
		float ch = smoothstep(0.6, 4.0, cd);
		// 물결은 떼를 지어 온다: 높은 곳과 낮은 곳이 넓게 갈마들어서 고른 줄무늬가 되지 않는다
		float group = 0.45 + 1.1 * texture(noise_a, p * 0.013 - vec2(t * 0.012, t * 0.003)).r;
		for (int i = 0; i < 5; i++) {
			vec4 q = swell[i];
			float len = 6.2832 / max(length(q.xy), 0.01);
			float seen_k = 1.0 - smoothstep(0.12, 0.40, pix_m / len); // 화소보다 잘아지는 물결은 거칠기로 넘긴다
			float a = q.w * ch * group;
			float s = dot(q.xy, p) + q.z;
			// 마루는 좁고 골은 넓다: 둘째 배음을 조금 더한다
			swell_sl += q.xy * a * (cos(s) - 0.35 * sin(2.0 * s)) * seen_k;
			swell_lost += dot(q.xy, q.xy) * a * a * 0.5 * (1.0 - seen_k * seen_k);
		}
		wind *= 1.0 + chop * chop_rough * ch * (0.6 + 0.8 * gust_wave(noise_a, p));
	}
	// 배의 자취: 높이의 차이에서 기울기를 얻는다. 화소가 크면 그만큼 넓게 재서 먼 자취가 자글거리지 않게 한다 (#61)
	vec3 wake = vec3(0.0);
	vec2 wake_sl = vec2(0.0);
	if (wake_box.w > 0.5) {
		vec2 wu = (p - wake_box.xy) * wake_box.z;
		float we = 1.0 - smoothstep(0.44, 0.495, max(abs(wu.x), abs(wu.y)));
		if (we > 0.001) {
			float wd = max(0.11, pix_m * 0.75);
			vec2 h = vec2(wd * wake_box.z, 0.0);
			wu += 0.5;
			wake = texture(wake_tex, wu).rgb * we;
			wake_sl = vec2(texture(wake_tex, wu + h.xy).r - texture(wake_tex, wu - h.xy).r, texture(wake_tex, wu + h.yx).r - texture(wake_tex, wu - h.yx).r)
				* 0.1 / (2.0 * wd) * we * wake_k;
			wind *= 1.0 - 0.6 * clamp(wake.b, 0.0, 1.0);
		}
	}
	if (drops > 0 && distance(p, drop[0].xy) < 5.0) {
		for (int i = 0; i < drops; i++) {
			vec2 to = p - drop[i].xy;
			float dr = length(to), age = drop[i].z;
			float wl = 0.13 + 0.07 * age;              // 물결의 길이: 긴 물결이 먼저 달아나서 고리는 갈수록 성글다
			float off = dr - 0.03 - 0.34 * age;        // 고리의 앞머리에서 잰 거리
			float wide = 0.07 + 0.11 * age;
			float k = drop[i].w * exp(-age / 0.95) / (1.0 + dr * 1.1) * exp(-off * off / (wide * wide));
			k *= 1.0 - smoothstep(0.22, 0.5, pix_m / wl); // 화소보다 잔 고리는 그리지 않는다
			wake_sl += to / max(dr, 0.02) * cos(off / wl * 6.2832) * k * 0.34;
		}
	}
	vec2 sl = (s1 * 0.70 + s2 * 0.72) * slope_rms * wind + wake_sl + swell_sl;
	vec3 nw = normalize(vec3(-sl.x, 1.0, -sl.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	float damp_near = mix(disp_amp, 1.0, smoothstep(0.02, 0.25, pix_m)); // 먼 물은 그대로 둔다
	vec2 sd = (d1 * 0.70 + d2 * 0.72) * slope_rms * wind * damp_near + wake_sl * wake_push + swell_sl * swell_mirror;
	vec3 nr = normalize(vec3(-sd.x, 1.0, -sd.y)); // 비친 그림과 프레넬에 쓰는 면 (고운 물결을 뺀 면)
	// 배의 그림자: 평평한 판에 그대로 드리우면 기둥과 뱃전이 자로 그은 듯한 조각이 된다. 그림자를 읽는 자리를 물결이 기운 만큼
	// 옮겨서, 실제 물에서처럼 가장자리가 물결을 따라 휘게 한다. 배 가까이에서만 한다 (#62, Claude가 정한 결정)
	if (hull_dim.x > 0.0 && shade_wave > 0.0) {
		float sn = shade_wave * (1.0 - smoothstep(4.0, 8.0, distance(p, hull_pos.xy)));
		vec2 so = clamp((sl * 0.45 + sd * 0.55) * sn, vec2(-0.45), vec2(0.45));
		LIGHT_VERTEX = VERTEX + (VIEW_MATRIX * vec4(so.x, 0.0, so.y, 0.0)).xyz;
	}

	// 화소보다 작아서 그림에 담기지 못한 물결의 기울기: 화소가 덮는 물의 넓이가 클수록 많다
	// 여기에 그림에서 덜어낸 물결을 더한다: 실제 물에서는 이 잔물결이 비친 그림을 흩뜨린다 (#27)
	float unres = slope_rms * wind * 0.8 * sqrt(smoothstep(0.02, 3.0, pix_m));
	float cut = slope_rms * wind * sqrt(1.0 - damp_near * damp_near) * 0.6;
	unres = sqrt(unres * unres + cut * cut + near_blur * near_blur * slope_rms * slope_rms * wind * wind * lost + swell_lost);

	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	float fres = 0.02 + 0.98 * pow(1.0 - clamp(dot(nr, v), 0.0, 1.0), 5.0);

	// 얕은 물: 바닥의 자갈이 물빛에 가려 흐리게 비친다
	vec2 duv = (p - depth_rect.xy) / depth_rect.zw;
	float depth = depth_max;
	if (duv.x > 0.0 && duv.y > 0.0 && duv.x < 1.0 && duv.y < 1.0) depth = texture(depth_tex, duv).r * depth_max;
	float sh = 1.0 - smoothstep(0.0, 3.6, depth);
	vec3 body = mix(deep, shallow, sh) * body_gain;
	// 비스듬히 보면 시선은 수면 바로 아래가 아니라 더 멀고 깊은 바닥에 닿는다. 바로 아래의 깊이로 가리면, 바닥이 급히 깊어지는
	// 턱의 윤곽이 얕은 물 위에 곧은 선으로 비친다. 시선을 따라 두 번 나아가며 닿는 바닥의 깊이를 어림한다 (#31)
	float seen = depth;
	if (depth < 3.0 && v.y > 0.02) {
		vec2 step_uv = -v.xz / v.y / depth_rect.zw;
		seen = max(seen, texture(depth_tex, duv + step_uv * min(seen, 6.0)).r * depth_max);
		seen = max(seen, texture(depth_tex, duv + step_uv * min(seen, 6.0)).r * depth_max);
	}
	float a = max(1.0 - exp(-seen / clear_depth * clamp(0.42 / max(v.y, 0.01), 1.0, 4.0)), edge_alpha); // 낮게 보면 물속을 더 길게 지난다

	// 물가의 물거품: 물결이 밀려와 얕은 띠를 덮었다 빠진다
	float swash = 0.5 + 0.5 * sin(t * 0.9 + p.x * 0.35 + p.y * 0.22 + texture(noise_a, p * 0.05).r * 6.0);
	float edge = smoothstep(0.03 + swash * 0.09, 0.0, depth);
	float lace = texture(noise_b, p * 0.35 + vec2(t * 0.02, 0.0)).r * 0.7 + texture(noise_b, p * 1.3 - vec2(0.0, t * 0.03)).r * 0.4;
	// 물가를 따라 거품이 모인 곳과 빠진 곳이 갈마든다: 한 줄로 고르게 이어진 흰 띠가 되지 않게 한다 (#31)
	float fpatch = smoothstep(0.5, 0.85, texture(noise_a, p * 0.13 + vec2(t * 0.003, 0.0)).r * 0.75 + texture(noise_b, p * 0.21).r * 0.25 + swash * 0.2);
	float foam = edge * mix(1.0, fpatch, foam_patch) * smoothstep(0.55 - foam_soft, 0.8 + foam_soft, lace + edge * 0.25) * 0.85 * foam_k;
	// 흰 조각 하나로 칠하면 종이를 오려 붙인 것처럼 보인다. 거품이 짙은 정도를 정하고, 방울의 벽부터 차오르게 한다.
	// 화소가 방울보다 커지면 그물을 읽지 못하므로 짙은 정도만 남긴다 (#32, Claude가 정한 결정)
	if (foam_net > 0.0 && edge > 0.002) {
		float dens = foam_dens * sqrt(edge * mix(1.0, fpatch, foam_patch)) * smoothstep(0.15, 0.95, lace + edge * 0.25);
		vec2 fq = p / 2.4 + (vec2(texture(noise_a, p * 0.21).r, texture(noise_b, p * 0.17).r) - 0.5) * 0.18 + vec2(t * 0.004, -t * 0.003);
		float fs = mix(0.12, 0.50, smoothstep(0.006, 0.035, max(length(dFdx(p)), length(dFdy(p)))));
		float net = smoothstep(1.0 - dens - fs, 1.0 - dens + fs, texture(waves, fq, 0.8).b);
		foam = mix(foam, net * mix(0.55, 0.80, dens) * foam_k, foam_net);
	}
	// 밀려온 얇은 물이 자갈을 덮은 동안에는 거품이 그 앞머리에 있다(terrain.gdshader의 run과 같은 식). 그동안 물의 판의 가장자리에는
	// 거품을 남기지 않는다: 거품이 나란한 두 줄로 보였다 (#32, Claude가 정한 결정)
	if (edge > 0.001 && swash_k > 0.0) {
		float ph = fract(t / swash_t + p.x * 0.021 + texture(noise_a, p * 0.012).r * 1.3);
		float amp = swash_h * (0.35 + 1.3 * texture(noise_a, p * 0.045 + 0.3).r);
		foam *= 1.0 - swash_k * smoothstep(0.004, 0.020, amp * smoothstep(0.0, 0.34, ph) * (1.0 - smoothstep(0.34, 1.0, ph)));
	}
	if (wf_base.y > -50.0) {
		float wd = length(p - wf_base.xz);
		float churn = 1.0 - smoothstep(3.0, 22.0 + lace * 10.0, wd);
		foam = max(foam, churn * smoothstep(0.40, 0.85, lace + churn * 0.25) * 0.55);
	}

	// 물속을 걷는 주인공의 다리 둘레: 물결이 고리로 퍼지고 옅은 거품이 인다. 밝기만 바꾸고 비친 그림은 밀지 않는다
	float ring = 0.0;
	float hd = length(p - hero_pos.xz);
	if (hero_pos.y < -0.02 && hd < 3.0) {
		ring = sin(hd * 12.0 - t * 6.0) * exp(-hd * 1.5) * (0.15 + 0.85 * hero_wake);
		foam = max(foam, (1.0 - smoothstep(0.18, 0.52, hd + (lace - 0.55) * 0.35)) * 0.45 * hero_wake);
	}

	if (wake.g > 0.004) foam = max(foam, clamp(wake.g, 0.0, 1.0) * wake_foam * smoothstep(0.25, 0.75, texture(noise_b, p * 0.32).r * 0.6 + texture(noise_b, p * 0.75 + 0.3).r * 0.4 + wake.g * 0.25));

	// 배의 물선: 앞뒤가 뾰족한 배의 반폭은 반폭 × (1 - |길이의 비율|^2.3)^0.8이다 (beach.py의 boat와 같은 식)
	float hull_ao = 0.0, hull_cut = 1.0;
	vec2 hpx = dFdx(p), hpy = dFdy(p);
	if (hull_dim.x > 0.0) {
		vec2 hq = p - hull_pos.xy;
		float ahead = hq.x * hull_pos.z + hq.y * hull_pos.w; // 이물 쪽이 +
		hq = vec2(hq.x * hull_pos.w - hq.y * hull_pos.z, ahead); // 옆, 앞뒤
		float sunk = clamp(dot(vec3(hq, 1.0), hull_tilt), -0.25, 0.25); // 이 자리의 배가 잠긴 깊이
		float hx = hq.x;
		hq = abs(hq);
		if (hq.x < hull_dim.y + 1.2 && hq.y < hull_dim.x + 1.2) {
			float hs = clamp(hq.y / hull_dim.x, 0.0, 0.995);
			float hb = 1.0 - pow(hs, 2.3);
			float hk = hull_dim.y / hull_dim.x * 1.84 * pow(hs, 1.3) * pow(hb, -0.2); // 물선이 휜 정도
			float he = max((hq.x - hull_dim.y * pow(hb, 0.8)) / sqrt(1.0 + hk * hk), hq.y - hull_dim.x); // 물선에서 바깥으로 잰 거리(m)
			he -= sunk * 0.95; // 뱃전이 위로 갈수록 45도쯤 벌어져서, 잠긴 만큼 물선이 바깥으로 옮겨 간다
			hull_ao = exp(-max(he, 0.0) / 0.20) * hull_shade;
			float run = clamp(hull_dim.z / 2.0, 0.0, 1.0);
			float bow = smoothstep(-0.6, 1.0, ahead / hull_dim.x);
			// 거품의 무늬는 배에 붙어서 뒤로 천천히 흐른다. 물에 붙이면 배가 달릴 때 무늬가 한 장에 수십 화소씩 지나가 알갱이가 깜박인다
			vec2 bq = vec2(hx, ahead + hull_dim.w);
			float bw = textureGrad(noise_b, bq * 0.45, hpx * 0.9, hpy * 0.9).r;
			float bit = textureGrad(noise_b, bq * 1.2 + 0.37, hpx * 3.0, hpy * 3.0).r * 0.65 + bw * 0.45;
			float hw = hull_line * (0.35 + 1.5 * bw) * mix(1.0, 1.0 + 1.6 * bow, run);
			foam = max(foam, (1.0 - smoothstep(hw * 0.15, hw, he)) * smoothstep(0.36, 0.86, bit) * hull_foam * mix(0.25, 0.45 + 0.55 * bow, run));
			hull_cut = smoothstep(-0.08, -0.05, he); // 배 안의 물은 그리지 않는다
		}
	}

	// 비친 산과 하늘: 물결에 기운 면에서 반사된 방향으로 refl_dist만큼 간 점을 반사 카메라에 투영한다.
	// 잔잔한 면에서는 이 점이 물의 점과 같은 화소에 비치고, 기운 면에서는 그만큼 옆의 그림을 읽는다.
	vec3 refl = vec3(0.0);
	if (refl_on > 0.5) {
		vec3 r = reflect(-v, nr);
		r.y = max(r.y, 0.01);
		vec2 ruv = refl_uv(wpos, normalize(r));
		// 수평선: 같은 방위로 거의 수평하게 반사된 방향이 비치는 줄. 흐림이 이 줄을 넘으면 반사 카메라가 물 밑에서 본 땅을
		// 읽어서 먼 물이 밝은 잿빛 띠가 된다. 그래서 흐리게 읽는 자리를 이 줄의 하늘 쪽에만 둔다.
		float hy = refl_uv(wpos, normalize(vec3(r.x, 0.01, r.z))).y;
		float up = sign(refl_uv(wpos, normalize(vec3(r.x, 0.3, r.z))).y - hy);
		// 화소보다 작은 물결은 반사된 방향을 위아래로 흩뜨린다(앞뒤로 기운 물결이 반사의 높이를 크게 바꾼다):
		// 그 기울기의 두 배만큼의 각도로 위아래로 흐린다. 반사 카메라의 세로 시야는 약 0.95 라디안이다.
		float dv = clamp(1.6 * unres / 0.95, refl_min, 0.07);
		// 옆으로 기운 물결은 반사의 방위를 기울기의 두 배에 내려다보는 각의 사인을 곱한 만큼 바꾼다(가로 시야 약 1.67
		// 라디안). 비스듬히 먼 물은 이 값이 작아서 예전의 비율(세로 흐림의 0.16배)을 아래 끝으로 둔다.
		float dh = clamp(max(1.6 * unres * v.y / 1.67, dv * 0.16), 0.0, 0.05);
		// 네 자리를 읽던 때의 흐림(±0.45, ±1.25배의 폭)과 같은 표준 편차로 읽는다 (#29)
		float sv = 0.83 * dv;
		refl = refl_blur(ruv, sv, hy, up, 0.0);
		// 옆으로 흩어지는 폭이 반사 그림의 화소 몇 개를 넘는 가까운 물은 옆으로도 흐린 판을 섞는다: 가는 폭포나 밝은 하늘의
		// 가장자리가 물결의 등성이마다 가는 실선으로 비치지 않고, 넓고 부드러운 빛으로 비친다.
		float dh_soft = max(1.6 * unres * v.y / 1.67, dv * 0.16 * soft_far);
		float m = soft_on * smoothstep(0.25, 1.0, dh_soft / soft_w);
		if (m > 0.002) {
			float ho = sqrt(max(dh * dh - soft_h * soft_h, 0.0));
			refl = mix(refl, (refl_blur(ruv + vec2(ho, 0.0), sv, hy, up, 1.0) + refl_blur(ruv - vec2(ho, 0.0), sv, hy, up, 1.0)) * 0.5, m);
		}
		// 바로 옆의 배와 사람: refl_dist만큼 먼 것으로 읽으면 물결에 실제보다 크게 흩어져 사라진다. 빛이 배에 닿는 자리를 읽는다 (#60)
		vec2 hr = p - hull_pos.xy;
		if (hull_dim.x > 0.0 && hull_near > 0.0 && dot(hr, hr) < (hull_dim.x + 7.0) * (hull_dim.x + 7.0)) {
			float rl = max(length(r.xz), 1e-3);
			vec2 rd = r.xz / rl;
			vec2 hit = hull_hit(vec2(hr.x * hull_pos.w - hr.y * hull_pos.z, hr.x * hull_pos.z + hr.y * hull_pos.w),
				vec2(rd.x * hull_pos.w - rd.y * hull_pos.z, rd.x * hull_pos.z + rd.y * hull_pos.w), r.y / rl);
			if (hit.y > 0.002) {
				vec4 cp = refl_vp * vec4(wpos + vec3(rd.x, r.y / rl, rd.y) * hit.x, 1.0);
				float part = hit.x / (hit.x + length(wpos - CAMERA_POSITION_WORLD)); // 가까운 것은 물결에 그만큼 덜 흩어진다
				refl = mix(refl, refl_blur(vec2(cp.x / cp.w * 0.5 + 0.5, 0.5 - cp.y / cp.w * 0.5), sv * part, hy, up, 0.0), hit.y * hull_near);
			}
		}
	}
	// 해의 반짝임: 물결이 해를 비추는 자리. 화소보다 작은 물결이 많으면 넓고 약하게 퍼진다.
	vec3 hv = normalize(normalize(sun_dir) + v);
	float e = mix(260.0, 60.0, smoothstep(0.0, 0.08, unres));
	float glint = pow(max(dot(nw, hv), 0.0), e) * sun_glint * sqrt(e / 260.0) * (0.35 + gust);

	// 바람이 스친 거친 물은 여러 방향으로 기운 면이 섞여서, 건너편의 어두운 벽 대신 하늘의 평균 빛을 띤다. 그래서 피요르드의
	// 물에는 어두운 거울과 은빛 띠가 갈마든다. 띠는 바람을 따라 길고, 가장자리가 넓고 느려서 움직여도 떨리지 않는다 (#29)
	// 무늬 하나의 크기는 거리의 lane_pow 제곱에 비례해 커진다. 크기를 하나로 두면 30~150 m 앞에서 화면의 큰 얼룩이 된다(폰에서
	// 사용자가 찾음). 두 배씩 큰 그림 둘을 거리로 섞고, 섞는 가운데에서 옅어지는 만큼 되돌린다
	vec2 lp = p + vec2(-t * lane_drift, 0.0);
	float ld = length(wpos - CAMERA_POSITION_WORLD);
	float lo = max(lane_pow * log2(max(ld, 1.0) / 60.0), lane_min);
	float lk = floor(lo);
	float lw = smoothstep(0.0, 1.0, lo - lk);
	float ls = exp2(-lk) / (lane_size * 8.0); // 노이즈 그림 한 장에 덩어리가 여덟 개쯤 있다
	// 단계마다 다른 각도로 돌리고 조금 휘어서 읽는다. 돌리지 않으면 되풀이되는 무늬의 줄이 시선과 나란해져서 소실점으로 모이는 빛줄기가 된다
	vec2 wq = lp * 0.0061;
	lp += (vec2(textureLod(noise_b, wq, 5.0).r, textureLod(noise_b, wq + 0.37, 5.0).r) - 0.5) * lane_size * 5.0; // 잔 노이즈로 휘면 대리석 무늬가 된다
	vec2 lpx = dFdx(lp), lpy = dFdy(lp);
	float a0 = lk * 2.4 + 0.6, a1 = a0 + 2.4;
	mat2 m0 = mat2(vec2(cos(a0), sin(a0)), vec2(-sin(a0), cos(a0))) * ls;
	mat2 m1 = mat2(vec2(cos(a1), sin(a1)), vec2(-sin(a1), cos(a1))) * (ls * 0.5);
	float n0 = textureGrad(noise_a, m0 * lp + lk * 0.37, m0 * lpx, m0 * lpy).r - 0.5;
	float n1b = textureGrad(noise_a, m1 * lp + (lk + 1.0) * 0.37, m1 * lpx, m1 * lpy).r - 0.5;
	float lane = mix(n0, n1b, lw) / sqrt(lw * lw + (1.0 - lw) * (1.0 - lw));
	lane += (texture(noise_b, lp * vec2(0.0021, 0.0042)).r - 0.5) * lane_big; // 바람이 넓게 스친 자리
	float ruffle = clamp(lane_mid + lane * lane_amp, 0.0, 1.0);
	refl = mix(refl, sheen_col, sheen_k * ruffle * (lane_from > 0.0 ? smoothstep(lane_from, lane_from * 3.0, length(wpos - CAMERA_POSITION_WORLD)) : smoothstep(0.004, 0.06, pix_m)) * refl_on);

	// 잔물결의 밝기: 느린 물결의 기울기를 줄이지 않고(disp_amp 없이) 읽은 면의 프레넬과, 비친 그림에 쓴 면의 프레넬의 차이
	vec2 srp = (d1 * 0.70 + d2 * 0.72) * slope_rms * wind;
	float fine = fine_k * (1.0 - smoothstep(fine_far * 0.3, fine_far, pix_m));
	if (fine > 0.01) {
		vec2 f1 = (textureLod(waves, p / 9.0 + vec2(tw * 0.040 * disp_time * fine_time, 0.0), max(n1 + fine_soft, fine_lod1) + fsr_bias).rg * 2.0 - 1.0) * 4.0;
		vec2 f2 = transpose(r2) * (textureLod(waves, (r2 * p) / 23.0 + vec2(tw * 0.013 * disp_time * fine_time, 0.31), max(n2 + fine_soft, fine_lod2) + fsr_bias).rg * 2.0 - 1.0) * 4.0;
		srp = mix(srp, (f1 * 0.70 + f2 * 0.72) * slope_rms * wind, fine);
	}
	srp += wake_sl;
	float fw = 0.02 + 0.98 * pow(1.0 - clamp(dot(normalize(vec3(-srp.x, 1.0, -srp.y)), v), 0.0, 1.0), 5.0);
	float ripple = (fw - fres) * ripple_k * mix(1.0, fine_gain, fine) * (0.35 + 0.65 * ruffle) * (1.0 - foam) + ring * 0.16;
	float rf = (fres + (1.0 - fres) * smoothstep(0.0, 0.2, sky_night.z) * mix(aurora_floor.x, aurora_floor.y, smoothstep(0.08, 0.55, (refl.g - refl.r) / max(refl.g, 1e-3)))) * (1.0 - foam);
	ALBEDO = mix(body * (1.0 - rf * refl_on), foam_col, foam);
	vec3 mir = max(refl * rf + sheen_col * ripple, refl * rf * 0.25);
	if (refl_knee > 0.0) {
		float ml = dot(mir, vec3(0.2126, 0.7152, 0.0722));
		float over = max(ml - refl_knee, 0.0);
		float knee = mix(1.0, (min(ml, refl_knee) + over / (1.0 + over / refl_knee)) / max(ml, 1e-4), 1.0 - smoothstep(0.10, 0.6, pix_m));
		mir *= knee;
	}
	EMISSION = (mir + sun_col * glint * (1.0 - foam)) * refl_on * (1.0 - hull_ao);
	ALBEDO *= 1.0 - hull_ao * (1.0 - foam * 0.7);
	ALPHA = clamp(mix(a, 1.0, fres) + foam * 0.8, 0.0, 1.0) * hull_cut;
	// 겨울: 잔잔하고 얕은 물가에 얇은 얼음이 언다. 가장자리는 들쭉날쭉하고, 조각난 판 사이로 물이 보인다. 얼음은 물결이 없고
	// 하늘을 흐리게만 비춘다. 물가에 붙은 쪽에는 눈이 얹힌다 (#33, Claude가 정한 결정)
	float ice = 0.0;
	if (snow_amount > 0.001 && depth < 2.2) {
		float i1 = texture(noise_a, p * 0.055 + 0.17).r;
		float i2 = texture(noise_b, p * 0.21).r;
		float i3 = texture(noise_b, p * 0.62 + 0.4).r;
		float reach = 0.18 + 1.05 * smoothstep(0.38, 0.68, i1) + (i2 - 0.5) * 0.5;
		ice = smoothstep(reach, reach - 0.10, depth);
		// 바깥으로 갈수록 금이 벌어져 조각으로 떨어진다. 한 장으로 끝나면 종이를 오려 놓은 것처럼 보였다 (독립 평가)
		float outer = smoothstep(reach - 0.55, reach - 0.05, depth);
		float cw = mix(0.035, 0.085, outer);
		float crack = smoothstep(cw * outer * 0.5, cw, abs(i2 - 0.5)) * smoothstep(0.0, 0.03, abs(i3 - 0.5) + 0.012);
		ice *= mix(1.0, smoothstep(0.10, 0.55, crack), outer);
		float white = smoothstep(0.44, 0.66, i3 * 0.5 + i1 * 0.5) * 0.40 + (1.0 - smoothstep(0.03, 0.22, depth)) * 0.50;
		vec3 ic = mix(ice_col * 0.42, mix(ice_col, SNOW_COL, 0.4), white) * mix(0.66, 1.0, crack);
		ic *= 1.0 + 0.45 * outer * (1.0 - smoothstep(cw, cw * 2.2, abs(i2 - 0.5))) * smoothstep(0.6, 1.0, crack); // 들린 가장자리에 서리가 앉아 밝다
		ice *= snow_amount;
		ALBEDO = mix(ALBEDO, ic * (1.0 - 0.35 * fres), ice);
		EMISSION = mix(EMISSION, sheen_col * fres * 0.55, ice);
		NORMAL = normalize(mix(NORMAL, (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz, ice));
		ALPHA = mix(ALPHA, 0.96, ice);
	}
	float hz = haze_amount(wpos, CAMERA_POSITION_WORLD);
	ALBEDO *= 1.0 - hz;
	EMISSION = mix(EMISSION, haze_rgb(wpos, CAMERA_POSITION_WORLD, hz > 0.02 ? mtn_lit(wpos + vec3(0.0, 8.0, 0.0)) : 1.0), hz);
	ROUGHNESS = mix(clamp(0.04 + unres * 2.0, 0.04, 0.4) + foam * 0.6, 0.45, ice);
	METALLIC = 0.0;
	SPECULAR = mix(mix(0.35, 0.1, foam), 0.0, refl_on);
	if (debug_mirror > 0.5) { ALBEDO = vec3(0.0); EMISSION = refl; ROUGHNESS = 1.0; SPECULAR = 0.0; ALPHA = 1.0; }
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); EMISSION = rm_color(RM_WATER); ROUGHNESS = 1.0; SPECULAR = 0.0; ALPHA = 1.0; }
}
