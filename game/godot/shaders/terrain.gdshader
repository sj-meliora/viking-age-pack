// 땅: 가까운 곳(걸을 수 있는 범위와 그 둘레)은 풀밭 위에 pipeline/terrain/bake.py가 구운 층(자갈, 바위, 흙, 숲의
// 바닥)을 칠하고, 먼 산은 높이와 경사로 칠한다(물가의 젖은 바위, 숲, 벼랑, 높은 곳의 히스, 눈).
// 두 칠은 가까운 격자의 가장자리 10 m에서 섞여서, 가까운 메시와 먼 메시의 이음매에서도 색이 같다.
// 색은 세계 좌표에서 잡아서 이음매가 없다.
shader_type spatial;
render_mode diffuse_burley;

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
// 가까운 곳의 층: R 자갈, G 바위, B 흙(개울 바닥), A 숲의 바닥. splat_rect는 (x0, z0, 폭, 깊이)다.
uniform sampler2D splat : repeat_disable, filter_linear;
// 물가의 자갈(tools/make_pebbles.py, 한 장이 2 m 사방): R 돌의 밝기, G 틈의 깊이, B 빛깔 / 노멀 맵 (#31)
uniform sampler2D peb_col : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D peb_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float peb_on = 1.0;    // 시험용: 0이면 옛 자갈(노이즈)로 그린다
uniform float wrack_k = 1.0;   // 시험용: 물이 높을 때 닿는 줄에 밀려온 마른 해초의 세기
uniform float peb_nk = 1.0;    // 자갈의 굴곡의 세기 (1.3에 밉맵을 낮추지 않으면 폰 조건에서 가까운 땅의 깜박임이 2.7배였고, 0.7은 돌이 납작한 그림처럼 보였다)
uniform float peb_bias = 1.0;  // 자갈 그림을 이만큼 흐린 밉맵에서 읽는다: 0.5배로 그려 키우는 폰에서 돌의 가장자리가 반짝이지 않게 한다
uniform float peb_fade = 28.0; // 이 거리(m)에서 자갈의 굴곡이 사라진다
// 풀 다발 사이의 짧은 풀(tools/make_turf.py, 한 장이 2 m 사방): R 잎의 밝기, G 틈의 깊이, B 마른 정도 / 노멀 맵 (#31)
uniform sampler2D turf_col : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D turf_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float turf_on = 1.0;   // 시험용: 0이면 매끈한 옛 땅으로 그린다
uniform float mead_on = 1.0;   // 시험용: 0이면 풀잎이 끝난 뒤의 땅을 매끈한 옛 색으로 칠한다
uniform vec3 mead_tip : source_color = vec3(0.312, 0.332, 0.136); // 무더기의 밝은 끝
uniform float mead_spec = 0.08; // 풀밭의 반사 (풀잎과 같게)
uniform vec3 mead_lo : source_color = vec3(0.176, 0.200, 0.084);  // 무더기 사이의 그늘
uniform float close_on = 1.0; // 농장에서 가까운 벼랑에 가까운 바위의 판과 틈을 잇는 정도 (시험용: 0이면 먼 벽의 칠)
uniform float turf_low = 0.35; // 해가 6도보다 낮을 때 남기는 굴곡의 몫
uniform float turf_nk = 0.8;   // 잎의 굴곡의 세기
uniform float turf_bias = 0.0; // 자갈처럼 조금 흐린 밉맵에서 읽어 폰에서 반짝이지 않게 한다
uniform float turf_fade = 26.0; // 이 거리(m)에서 풀 그림이 사라지고 풀밭 전체의 색만 남는다
uniform vec3 turf_dry : source_color = vec3(0.40, 0.35, 0.20);
uniform float turf_dk = 0.34;   // 마른 잎이 섞이는 양
uniform float turf_lum = 1.02; // 다발 사이의 땅은 다발에 가려서 잎의 끝보다 어둡다
uniform vec4 splat_rect = vec4(-72.0, -70.0, 144.0, 120.0);

uniform vec3 grass_a : source_color = vec3(0.181, 0.203, 0.083); // 풀잎의 색(grass.gdshader)과 함께 바꾼다 (#29)
uniform vec3 grass_b : source_color = vec3(0.298, 0.307, 0.132);
uniform vec3 dry : source_color = vec3(0.42, 0.38, 0.17);
uniform vec3 dirt : source_color = vec3(0.30, 0.24, 0.17);
uniform vec3 rock : source_color = vec3(0.335, 0.322, 0.296);
global uniform float rock_fill; // 그늘진 바위가 볕 든 풀밭과 자갈에서 되받는 빛. 날씨마다 world.gd가 넣는다 (#30)
uniform float rock_age = 1.0; // 바위의 큰 얼룩: 이끼가 앉은 초록과 녹물의 갈색 (#30)
uniform vec3 gravel : source_color = vec3(0.40, 0.39, 0.36);
uniform vec3 soil : source_color = vec3(0.16, 0.13, 0.10);
uniform float rib_dk = 0.55;  // 갈비뼈의 등에 앉은 히스의 어두운 얼룩
uniform float rib_soft = 0.9; // 먼 비탈의 이어진 줄을 얼룩마다 끊는 정도
uniform vec3 floor_lo : source_color = vec3(0.150, 0.158, 0.085); // 숲 바닥의 무더기 사이
uniform vec3 floor_hi : source_color = vec3(0.310, 0.322, 0.172); // 숲 바닥의 이끼와 풀의 끝
uniform vec3 needle_col : source_color = vec3(0.300, 0.240, 0.145);
uniform vec3 shrub_col : source_color = vec3(0.158, 0.196, 0.100);
uniform vec3 moss_floor : source_color = vec3(0.10, 0.14, 0.05);
uniform vec3 grass_far : source_color = vec3(0.230, 0.265, 0.109); // 풀잎이 끝나는 거리에서 풀밭이 보이는 색
// 먼 산
global uniform vec3 day_tint; // 늦은 오후에 견준 하늘빛 (#37)
uniform float far_light = 1.0; // 먼 산과 벽의 밝기. 땅이 받는 하늘빛을 올려도 먼 산이 바래지 않게 되돌린다 (#29)
uniform vec3 spruce : source_color = vec3(0.10, 0.16, 0.10);
uniform vec3 pine : source_color = vec3(0.15, 0.20, 0.11);
uniform vec3 birch_col : source_color = vec3(0.28, 0.34, 0.14);
uniform vec3 heath : source_color = vec3(0.36, 0.31, 0.20);
uniform vec3 heath_green : source_color = vec3(0.30, 0.33, 0.16);
uniform float rock_bump = 0.9;
uniform vec3 cliff : source_color = vec3(0.37, 0.37, 0.36);
uniform vec3 rust : source_color = vec3(0.36, 0.30, 0.24);
uniform vec3 lichen_col : source_color = vec3(0.50, 0.50, 0.45);
uniform vec3 snow_col : source_color = vec3(0.90, 0.92, 0.95);
// 먼 땅의 상세 지도: RG 기울기(x, z), B 둘레보다 높은 정도, A 나무가 덮은 정도. far_rect는 (x0, z0, 폭, 깊이)다.
global uniform float wind_strength;
uniform float wind_k = 0.60;    // 바람이 지나가는 풀밭이 밝아지는 정도 (#32)
uniform float swash_h = 0.055;  // 밀려오는 물결이 자갈 위로 오르는 높이 (m). 해변의 기울기가 0.06이라 1 m 안팎을 덮는다 (#32)
uniform float swash_under = 0.0; // 시험용: 1이면 전처럼 물속 12 cm까지 칠한다
uniform float swash_t = 5.6;    // 한 번 밀려왔다 물러나는 시간 (초)
uniform vec3 swash_water : source_color = vec3(0.235, 0.270, 0.215); // water.gdshader의 shallow와 같은 빛
uniform vec3 swash_foam : source_color = vec3(0.72, 0.74, 0.73);     // water.gdshader의 foam_col과 같은 빛
uniform float froth_net = 1.0; // 밀려온 거품을 돌 틈을 따라 성긴 그물로 그린다 (0이면 전의 흰 조각)
uniform sampler2D far_map : repeat_disable, filter_linear_mipmap_anisotropic;
uniform vec4 far_rect = vec4(-2048.0, -2048.0, 4096.0, 4096.0);
// 폭포: 건너편 벽의 골(x = wf.x)을 따라 물까지 내리는 흰 물줄기. 땅의 겉면에 직접 그려서 늘 골에 붙어 흐른다.
// wf는 (골의 x, 아래 끝의 z, 위 끝의 z, 위 끝의 높이)다.
uniform vec4 wf = vec4(0.0, 0.0, 0.0, -1.0);
// 벼랑의 그림(tools/make_cliff.py, 벽을 옆에서 본 128 m 사방): RG 겉면의 기울기, B 밝기, A 풀이 앉는 턱 (#30)
// 상세 지도는 위에서 내려다본 것이라 가파른 벽에서 세로로 늘어나, 붓으로 문지른 것처럼 보였다.
uniform sampler2D cliff_map : repeat_enable, filter_linear_mipmap_anisotropic;
uniform float cliff_on = 1.0;   // 시험용: 0이면 벼랑의 그림을 덧입히지 않는다
uniform float cliff_nk = 1.5;  // 굴곡의 세기
uniform float cliff_tk = 0.9;   // 밝기의 세기
uniform float wall_sm = 1.0;   // 가파른 벽에서는 위에서 내려다본 상세 지도의 잔 기울기를 버리고 10 m 남짓의 큰 굴곡만 남긴다 (#30)
uniform float cfar_lo = 0.7;   // 1.4 km 밖에서 남기는 벼랑의 굴곡
uniform float far_clump = 1.0;  // 먼 비탈의 덤불과 너덜 돌의 세기
uniform float cliff_soft = 0.8; // 가장 센 굴곡을 누르는 정도
uniform float cliff_bias = 0.8; // 이만큼 흐린 밉맵에서 읽는다: 0.5배로 그려 키우는 폰에서 카메라를 돌릴 때 반짝이지 않게 한다
uniform float cloud_shadow_k = 0.5; // 구름의 그늘이 해의 빛을 가리는 정도 (흐린 날은 0)
uniform float tree_line = 600.0;
uniform float snow_line = 1150.0;

// 롱하우스의 마당 (world.gd의 yard_grass와 같은 자리): 처마 밑의 젖은 흙, 문 앞에서 나가는 길과 자갈
uniform vec4 house = vec4(0.0, 0.0, 1.0, 0.0); // 가운데의 x, z와 돌린 각의 cos, sin
uniform vec2 house_half = vec2(0.0);
uniform vec2 path_a; // 문 앞
// 길과 밭 (pipeline/structures/farm_layout.py가 굽는다, splat과 같은 범위): R 길(가운데 1, 가장자리 2/3), G 갈아엎은 흙, B 울타리 밑 (#18)
uniform sampler2D farm_tex : hint_default_black, repeat_disable, filter_linear;
uniform sampler2D feet_tex : hint_default_black, repeat_disable, filter_linear_mipmap; // 물체의 밑동에 가까운 정도 (world.gd의 _feet)
uniform vec4 feet_rect = vec4(0.0);
uniform float feet_k = 0.62; // 밑동의 그늘의 세기 (시험용: --tparam=feet_k:0)
uniform vec3 wallow; // 돼지가 뒹구는 진흙 웅덩이의 (x, z, 반지름) (#20)
uniform vec4 pen; // 돼지우리의 (x0, z0, x1, z1). 이 안의 흙은 짐승이 밟은 진흙이다
uniform vec3 path_col : source_color = vec3(0.335, 0.285, 0.205); // 밟혀서 드러난 마른 흙
// 길바닥의 흙(tools/make_dirt.py, 한 장이 2.4 m 사방): R 흙의 밝기, G 돌(0이면 흙), B 틈의 그늘 / 노멀 맵 (#31)
uniform sampler2D dirt_col : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D dirt_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float dirt_on = 1.0;    // 시험용: 0이면 옛 흙(노이즈)으로 그린다
uniform float dirt_nk = 0.9;    // 흙의 굴곡의 세기
uniform float dirt_bias = 0.6;  // 자갈처럼 조금 흐린 밉맵에서 읽어 폰에서 반짝이지 않게 한다
uniform float row_k = 0.30;     // 이랑의 줄을 지우는 자리: 화소 하나가 줄의 이만큼을 덮으면 고른 색이 된다
uniform float dirt_fade = 24.0; // 이 거리(m)에서 흙의 굴곡이 사라진다
uniform vec3 dirt_soil : source_color = vec3(0.392, 0.344, 0.262);
// 길의 가운데에 밟히지 않은 풀이 남는 구간 (0~1). farm.gd의 path_strip과 같은 식이다
float path_strip(vec2 q) {
	return smoothstep(0.0, 0.55, sin(q.x * 0.23 + 1.3) * sin(q.y * 0.19 + 0.4) + 0.35 * sin((q.x + q.y) * 0.41));
}
uniform float path_k = 1.0;

#include "res://shaders/cloud_shadow.gdshaderinc"
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/wind.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
#include "res://shaders/haze.gdshaderinc"
#include "res://shaders/mountain_shade.gdshaderinc"
#include "res://shaders/rock_joints.gdshaderinc"
#include "res://shaders/meadow.gdshaderinc"

varying vec3 wpos;
varying vec3 wnorm;
#if defined(FAR_SUN) || defined(NEAR_SUN)
varying float v_lit; // 산의 그늘 밖이면 1
varying float v_f0;  // 반사율. light()는 SPECULAR를 읽지 못한다
#endif

float seg_dist(vec2 p, vec2 a, vec2 b) {
	vec2 ab = b - a;
	float t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
	return length(a + ab * t - p);
}

// 갈라진 바위의 벼랑 가장자리에 가까운 정도 (world.gd의 _ledge_edge_tex, 겨울에만 읽는다)
uniform sampler2D ledge_edge : hint_default_black, filter_linear, repeat_disable;
uniform vec4 ledge_rect = vec4(0.0, 0.0, 1.0, 1.0);

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	// 땅의 메시에는 접선이 없다: 그림을 세계의 x, z로 읽으므로 접선은 +x, 종법선은 그림의 위쪽(-z)이다 (#31)
	TANGENT = normalize(vec3(1.0, 0.0, 0.0) - NORMAL * NORMAL.x);
	BINORMAL = normalize(cross(NORMAL, TANGENT));
}

// 세 방향으로 읽어 법선으로 섞은 노이즈 (가파른 벽에서 무늬가 늘어나지 않는다)
uniform float tri_up = 0.5;
// 몫이 1%보다 작은 방향은 0으로 만들어 읽지 않는다. 평평한 땅과 곧은 벽에서는 셋 가운데 하나만 읽는다 (#26)
vec3 tri_cut(vec3 w) {
	w = max(w - 0.01, vec3(0.0));
	return w / (w.x + w.y + w.z);
}
float tri_r(sampler2D t, vec3 wp, vec3 n, float s, float o) {
	// 땅에 서서 비탈을 보면 위에서 읽은 무늬는 눌리고, 옆에서 읽은 무늬는 눌리지 않는다. 그래서 옆면의 몫을 키운다 (#30)
	vec3 w = pow(abs(n) * vec3(1.0, tri_up, 1.0), vec3(4.0));
	w = tri_cut(w / (w.x + w.y + w.z));
	float r = 0.0;
	if (w.x > 0.0) r += texture(t, wp.zy * s + o).r * w.x;
	if (w.y > 0.0) r += texture(t, wp.xz * s + o).r * w.y;
	if (w.z > 0.0) r += texture(t, wp.xy * s + o).r * w.z;
	return r;
}

// 먼 벽의 무늬를 농장의 가운데에서 바라본 방향으로 입힌다. 벽을 비껴 보면 어떤 방향에서 입힌 무늬도 화면에서 한쪽으로 눌려
// 붓으로 문지른 줄처럼 보인다. 주인공은 농장 안(가운데에서 130 m 안)만 다니고 벽은 400 m 밖에 있으므로, 농장에서 본 방위각과
// 높이로 읽으면 어디에 서서 봐도 무늬가 거의 눌리지 않는다. 무늬의 크기는 700 m 거리에서 세 방향으로 읽을 때와 같다.
// (#30, Claude가 정한 결정)
const vec2 VIEW_C = vec2(25.0, 20.0);
const float VIEW_R = 700.0;
uniform float view_r0 = 130.0; // 이 거리(m)부터 보는 방향으로 읽는다
uniform float view_on = 1.0; // 시험용: 0이면 세 방향으로만 읽는다
const float PLANT_R = 60.0;
const float PLANT_EYE = 10.0; // 사람의 눈높이로 잡으면 평지가 비탈로 바뀌는 자리에서 높이가 멈춰 무늬가 소용돌이친다
uniform float plant_on = 1.0; // 시험용: 0이면 비탈과 먼 풀밭의 무더기를 땅의 좌표로만 읽는다
uniform float floor_calm = 0.7; // 숲 비탈의 칠에서 밝고 어두운 차이를 더는 정도(0~1)
uniform float plant_k = 0.8;  // 무더기의 윗면과 밑의 밝기 차이
// 비탈의 덤불과 먼 풀밭의 무더기: 땅의 좌표로 칠하면 비스듬히 본 무늬가 눌려서 가로로 쓸린 붓 자국이 된다. 실제 덤불은 서 있어서
// 눌려 보이지 않는다. 먼 벽처럼 농장에서 본 방향과 올려본 높이로 읽고, 바로 위와 견줘 윗면은 밝고 밑은 어둡게 한다.
// 돌려주는 값: x는 무더기, y는 윗면(+)과 밑(-) (#30, Claude가 정한 결정)
vec2 plant_tex(sampler2D t, vec2 q, vec2 dqx, vec2 dqy, float s, float o) {
	vec2 k = vec2(max(round(TAU * PLANT_R * s), 1.0) / TAU, -PLANT_R * s);
	float a = textureGrad(t, q * k + o, dqx * k, dqy * k).r;
	float b = textureGrad(t, (q + vec2(0.0, 0.05 / (PLANT_R * s))) * k + o, dqx * k, dqy * k).r;
	return vec2(a, a - b);
}
// 비탈(7~14도 넘게)에서는 옆에서 본 면(가로와 높이)으로 읽는다. 어디에 서서 보아도 눌리지 않는다. 평지에서는 높이가 변하지 않아 쓸 수 없다
vec2 plant_side(sampler2D t, vec3 wp, vec3 n, float s, float o) {
	vec2 w = pow(abs(n.xz) + 1e-3, vec2(4.0));
	w /= w.x + w.y;
	float u = 0.05 / s;
	float a = texture(t, vec2(wp.z, -wp.y) * s + o).r * w.x + texture(t, vec2(wp.x, -wp.y) * s + o + 0.31).r * w.y;
	float b = texture(t, vec2(wp.z, -wp.y - u) * s + o).r * w.x + texture(t, vec2(wp.x, -wp.y - u) * s + o + 0.31).r * w.y;
	return vec2(a, a - b);
}
float view_tex(sampler2D t, vec2 q, vec2 dqx, vec2 dqy, float s, float o) {
	float turns = max(round(TAU * VIEW_R * s), 1.0); // 한 바퀴에 무늬가 정수 번 들어가야 북쪽에서 이음매가 없다
	vec2 k = vec2(turns / TAU, VIEW_R * s);
	return textureGrad(t, q * k + o, dqx * k, dqy * k).r;
}

float far_tex(sampler2D t, vec3 wp, vec3 n, vec2 q, vec2 dqx, vec2 dqy, float w, float s, float o) {
	if (w > 0.999) return view_tex(t, q, dqx, dqy, s, o);
	float a = tri_r(t, wp, n, s, o);
	return w < 0.001 ? a : mix(a, view_tex(t, q, dqx, dqy, s, o), w);
}

// 세 방향에서 비춘 노이즈 (가파른 면의 바위)
float tri3(sampler2D t, vec3 q, vec3 b, float s) {
	float r = 0.0;
	if (b.x > 0.0) r += texture(t, q.zy * s).r * b.x;
	if (b.y > 0.0) r += texture(t, q.xz * s).r * b.y;
	if (b.z > 0.0) r += texture(t, q.xy * s).r * b.z;
	return r;
}

void fragment() {
#ifdef REFLECT_PASS
	// 물에 비친 그림: 물 밑의 땅은 반사 카메라와 물의 면 사이에 있으므로 잘라낸다
	// 다만 물로 곧게 떨어지는 바위의 발치는 거리의 2%만큼 물 밑까지 남긴다. 비친 그림을 위아래로 흐리게 읽을 때 바위의 밑과 수평선
	// 사이로 먼 하늘이 새어 들어와서, 곶 앞의 물에 네모난 흰 조각이 생겼다 (#29)
	// 200 m보다 먼 물가는 비탈과 관계없이 남긴다: 폭포 밑의 부채꼴 바닥은 완만해서 잘려 나갔고, 그 자리로 밝은 하늘이 네모난
	// 구멍으로 드러나 폭포 밑의 물에 흰 띠가 졌다 (#29)
	float rd = distance(wpos.xz, CAMERA_POSITION_WORLD.xz);
	bool foot = rd > 200.0 || normalize(wnorm).y < 0.88 || (wpos.x < -46.0 && wpos.z > 26.0); // 서쪽 곶의 앞은 물 밑의 턱이 평평해서 자리로 고른다
	if (wpos.y < -0.05 && (!foot || wpos.y < -0.02 * rd)) discard;
#endif
	vec2 p = wpos.xz;
	vec3 nw = normalize(wnorm);
	float slope = 1.0 - nw.y;
	vec2 suv = (p - splat_rect.xy) / splat_rect.zw;
	vec2 edge = min(suv, 1.0 - suv) * splat_rect.zw; // 가장자리까지의 거리(m)
	// 서쪽 끝(x -96)은 바위 비탈 뒤라서 5 m만에 넘어간다 (#30)
	float w_near = smoothstep(0.0, 10.0, min(min(suv.x * splat_rect.z * 2.0, (1.0 - suv.x) * splat_rect.z), edge.y));
#ifdef DEEP_PASS
	w_near = 0.0; // 깊은 바닥은 가까운 격자의 밖에만 있다
#endif
	float cam_d = distance(CAMERA_POSITION_WORLD, wpos);
	// 가까운 칠과 먼 칠이 끝에 넘기는 값. 한쪽만 셈하면 다른 쪽은 이 값으로 남고, 섞는 몫이 0이라 화면에 나오지 않는다 (#26)
	vec4 sp = vec4(0.0);
	float n2 = 0.5;
	vec2 tu1 = vec2(0.0);
	vec2 tu2 = vec2(0.0);
	float tsel = 0.0;
	float turf_w = 0.0;
	float bare = 0.0;
	vec3 near_col = vec3(0.0);
	float pside = 0.0;
	float wet = 0.0;
	vec2 pu1 = vec2(0.0);
	vec2 pu2 = vec2(0.0);
	float psel = 0.0;
	float film = 0.0;
	float gloss = 0.0;
	float rk = 0.0;
	float rw = 0.0;
	vec3 rock_n = nw;
	float yard = 0.0;
	float grav = 0.0;
	float trod = 0.0;
	float furrow = 0.0;
	float rows = 1.0;
	float mud = 0.0;
	float puddle = 0.0;
	vec2 du1 = vec2(0.0);
	vec2 du2 = vec2(0.0);
	float dsel = 0.0;
	float snw = 0.0;
	float w_map = 0.0;
	vec3 fn = nw;
	vec3 fns = nw;
	float fslope = 0.0;
	float rib = 0.0;
	float thin = 0.0;
	float homely = 0.0;
	float close_w = 0.0;
	float gw = 0.0;
	vec3 cliff_d = vec3(0.0);
	float cliff_w = 0.0;
	vec3 far_col = vec3(0.0);
	float shore_band = 0.0;
	float sn = 0.0;
	float wfall = 0.0;
	if (w_near > 0.0) { // 먼 벽에서는 풀밭과 자갈, 길의 칠을 셈하지 않는다 (#26)
		float n1 = texture(noise_a, p * 0.013).r;
		n2 = texture(noise_a, p * 0.071 + 0.37).r;
		float n3 = texture(noise_b, p * 0.43).r;
		float n4 = texture(noise_b, p * 2.1).r;

		// ---- 가까운 곳: 풀밭과 구운 층
		sp = texture(splat, clamp(suv, 0.0, 1.0));
		// 바위의 층은 0.5 m 한 칸이라 가장자리가 흐리게 번져서, 숲 비탈에 잿빛 얼룩이 뿌옇게 섞여 보였다. 잔 노이즈로 가장자리를
		// 끊어서 흙과 이끼가 바위를 덮는 선이 들쭉날쭉하고 또렷하게 한다 (#30)
		sp.g = smoothstep(0.30, 0.62, sp.g + ((n3 - 0.5) * 0.5 + (n4 - 0.5) * 0.3) * smoothstep(0.02, 0.3, sp.g));

		vec3 g = mix(grass_a, grass_b, smoothstep(0.35, 0.75, n1));
		g = mix(g, dry, smoothstep(0.6, 0.9, n2 * 0.8 + n1 * 0.3) * 0.4);
		// 풀잎이 끝나는 거리(16~26 m) 밖에서는 땅이 풀밭 전체의 색을 맡는다: 풀잎의 끝과 뿌리가 섞인 빛으로 바꿔서,
		// 풀이 끝나는 자리에 밝은 띠가 지지 않게 한다
		g = mix(g, grass_far * (0.85 + 0.3 * n1), smoothstep(12.0, 30.0, cam_d) * 0.65);
		// 풀잎이 끝난 뒤의 풀밭: 매끈하면 골프장처럼 보인다. 풀 무더기(0.7~3 m)의 밝은 끝과 그늘, 마른 자리를 칠한다 (#31)
		vec2 gr = p - VIEW_C;
		float grl = max(length(gr), 1.0);
		float pw0 = plant_on * smoothstep(30.0, 46.0, grl) * smoothstep(14.0, 30.0, cam_d);
		vec2 gq = vec2(atan(gr.x, gr.y), (wpos.y - PLANT_EYE) / grl + grl * 0.0008);
		vec2 gqx, gqy;
		{
			vec3 wx = dFdx(wpos), wy = dFdy(wpos);
			float i2 = 1.0 / (grl * grl);
			gqx = vec2((wx.x * gr.y - wx.z * gr.x) * i2, wx.y / grl + dot(gr, wx.xz) / grl * (0.0008 - (wpos.y - PLANT_EYE) * i2));
			gqy = vec2((wy.x * gr.y - wy.z * gr.x) * i2, wy.y / grl + dot(gr, wy.xz) / grl * (0.0008 - (wpos.y - PLANT_EYE) * i2));
		}
		float mw = smoothstep(8.0, 24.0, cam_d) * mead_on;
		if (mw > 0.01) {
			float t1 = texture(noise_b, p * 0.115 + 0.41).r;
			float ts = pw0 < 1.0 ? t1 * 0.5 + texture(noise_b, p * 0.37 + 0.17).r * 0.5 : 0.0; // 1이면 아래의 무더기로 모두 바뀐다 (#26)
			float te = 0.0;
			if (pw0 > 0.01) {
				vec2 m1 = plant_tex(noise_b, gq, gqx, gqy, 0.21, 0.41);
				vec2 m2 = plant_tex(noise_b, gq, gqx, gqy, 0.67, 0.17);
				ts = mix(ts, m1.x * 0.5 + m2.x * 0.5, pw0);
				te = (m1.y + m2.y) * pw0;
			}
			// 비탈의 아래쪽 풀밭도 숲의 바닥처럼 얼룩의 차이를 던다 (#31)
			float mcalm = floor_calm * smoothstep(0.007, 0.028, slope);
			ts = mix(ts, 0.48, mcalm);
			te *= 1.0 - mcalm;
			float tus = smoothstep(0.22, 0.74, ts);
			vec3 mc = mix(mead_lo, mead_tip, tus) * (0.86 + 0.28 * n1) * clamp(1.0 + te * plant_k, 0.6, 1.35);
			mc = mix(mc, turf_dry * 1.12, smoothstep(0.52, 0.74, n2 * 0.7 + t1 * 0.3) * 0.5);
			g = mix(g, mc, mw);
		}
		// 다발 사이의 땅: 짧은 풀과 마른 잎, 토끼풀이 섞인 그림. 자갈처럼 두 번(돌려서 크기를 달리해) 읽어 되풀이를 줄인다 (#31)
		tu1 = p * 0.5 + 0.13;
		tu2 = mat2(vec2(0.6, 0.8), vec2(-0.8, 0.6)) * p * 0.37 + vec2(0.71, 0.29);
		turf_w = turf_on * (1.0 - smoothstep(turf_fade * 0.4, turf_fade, cam_d));
		if (turf_w > 0.01) {
			tsel = smoothstep(0.44, 0.56, texture(noise_a, p * 0.11 + 0.23).r);
			vec3 tc = mix(texture(turf_col, tu1, turf_bias).rgb, texture(turf_col, tu2, turf_bias).rgb, tsel);
			vec3 tg = mix(g, turf_dry * (0.75 + 0.5 * n1), clamp(tc.b * 1.25 - 0.3, 0.0, 1.0) * turf_dk);
			tg *= (0.40 + 1.15 * tc.r) * (0.42 + 0.58 * smoothstep(0.12, 0.6, tc.g)) * 1.12 * turf_lum;
			g = mix(g, tg, turf_w);
		}
		g = meadow_tint(noise_a, p, g);
#ifndef REFLECT_PASS
		// 풀잎이 서지 않는 먼 풀밭에도 같은 바람이 지나간다. 눌려 보이는 먼 곳에서는 밉맵이 띠를 저절로 지운다 (#32)
		if (gust_a.y + gust_b.y > 0.001 && cam_d < 240.0 && snow_amount < 0.99) {
			g *= 1.0 + wind_k * gust_wave(noise_a, p) * wind_strength * (1.0 - snow_amount) * (1.0 - smoothstep(140.0, 240.0, cam_d));
		}
#endif
		// 흙이 드러난 자리: 군데군데의 얼룩
		bare = smoothstep(0.72, 0.82, n2 * 0.75 + n3 * 0.35) * 0.6;
		near_col = mix(g, dirt * (0.8 + 0.4 * n4), bare);
		pside = smoothstep(0.007, 0.028, slope);
		if (sp.a > 0.002) { // 숲의 바닥이 없는 화소에서는 셈하지 않는다 (#26)
			// 숲의 바닥: 이끼와 떨어진 바늘잎, 어두운 블루베리 덤불이 얼룩진다. 나무는 world.gd가 심는다.
			// 이끼와 풀의 무더기(1~3 m)를 바탕으로, 마른 바늘잎과 블루베리 덤불을 얼룩으로 섞는다. 밝기의 차이를 작게 둔다. (처음에는 이끼가 거의
			// 검고 덤불의 색을 선형 값으로 적어 이끼보다 밝아서, 비탈이 검은 바탕의 연두색 점무늬로 보였다.) (#30, Claude가 정한 결정)
			float ft = 0.0;
			float shrub = 0.0;
			float bush_e = 0.0;
			float pslope = max(pw0, pside * smoothstep(6.0, 18.0, cam_d) * plant_on);
			if (pslope < 1.0) { // 1이면 아래의 무더기로 모두 바뀌므로 읽지 않는다 (#26)
				ft = smoothstep(0.24, 0.74, texture(noise_b, p * 0.13 + 0.61).r * 0.5 + texture(noise_b, p * 0.41 + 0.09).r * 0.5);
				shrub = smoothstep(0.5, 0.7, texture(noise_b, p * 0.55 + 0.13).r * 0.7 + n2 * 0.4);
			}
			if (pslope * sp.a > 0.01) {
				vec2 f1v = vec2(0.0), f2v = vec2(0.0), f3v = vec2(0.0);
				if (pside < 1.0) { // 비탈에서는 아래의 옆면만 쓴다: 몫이 0인 쪽은 읽지 않는다 (#26)
					f1v = plant_tex(noise_b, gq, gqx, gqy, 0.17, 0.61) * (1.0 - pside);
					f2v = plant_tex(noise_b, gq, gqx, gqy, 0.53, 0.09) * (1.0 - pside);
					f3v = plant_tex(noise_b, gq, gqx, gqy, 0.29, 0.13) * (1.0 - pside);
				}
				if (pside > 0.0) {
					f1v += plant_side(noise_b, wpos, nw, 0.17, 0.61) * pside;
					f2v += plant_side(noise_b, wpos, nw, 0.53, 0.09) * pside;
					f3v += plant_side(noise_b, wpos, nw, 0.29, 0.13) * pside;
				}
				ft = mix(ft, smoothstep(0.24, 0.74, f1v.x * 0.5 + f2v.x * 0.5), pslope);
				shrub = mix(shrub, smoothstep(0.50, 0.62, f3v.x * 0.62 + f2v.x * 0.38), pslope);
				bush_e = (f1v.y * 0.8 + f2v.y + f3v.y * 1.4) * pslope;
			}
			vec3 ff = mix(floor_lo, floor_hi, ft) * (0.88 + 0.24 * n4);
			ff = mix(ff, needle_col * (0.8 + 0.4 * n4), smoothstep(0.50, 0.68, n1 * 0.55 + n2 * 0.5) * 0.6);
			ff = mix(ff, shrub_col * (0.75 + 0.5 * n3), shrub * 0.75);
			ff *= clamp(1.0 + bush_e * plant_k * 0.75, 0.5, 1.35);
			// 비껴 본 비탈에서는 어떤 얼룩도 한쪽으로 눌려 번진 붓 자국이 된다. 얼룩의 차이를 덜고, 무늬는 심어 둔 풀과 고사리가 맡는다 (#31)
			vec3 fmid = mix(mix(floor_lo, floor_hi, 0.5), needle_col, 0.18);
			ff = mix(ff, fmid * (0.8 + 0.4 * dot(ff, vec3(0.33)) / max(dot(fmid, vec3(0.33)), 1e-3) * 0.5), floor_calm * pside * smoothstep(8.0, 22.0, cam_d));
			near_col = mix(near_col, season_green(ff, n1, 0.55), sp.a);
		}
		// 흙(개울 바닥)
		near_col = mix(near_col, soil * (0.7 + 0.6 * n4), sp.b);
		if (sp.r > 0.002) { // 자갈이 없는 화소에서는 셈하지 않는다 (#26)
			// 자갈: 잿빛 돌이 박힌 해변. 물가는 젖어서 어둡다.
			float pebble = peb_on < 1.0 ? smoothstep(0.45, 0.7, texture(noise_b, p * 3.1).r) : 0.0; // 옛 자갈에만 쓴다
			vec3 grav_col = gravel * (0.62 + 0.55 * pebble) * (0.85 + 0.3 * n3);
			wet = 1.0 - smoothstep(0.05, 0.45 + n3 * 0.2, wpos.y);
			// 물에 닳은 둥근 자갈: 2 m 한 장을 두 번(돌려서 크기를 달리해) 읽고, 큰 얼룩마다 한쪽을 골라 되풀이가 덜 보이게 한다 (#31)
			pu1 = p * 0.5;
			pu2 = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p * 0.41 + vec2(0.37, 0.71);
			psel = smoothstep(0.46, 0.54, texture(noise_a, p * 0.09 + 0.5).r);
			vec3 pc = mix(texture(peb_col, pu1, peb_bias).rgb, texture(peb_col, pu2, peb_bias).rgb, psel);
			vec3 pstone = gravel * vec3(0.91, 0.97, 1.11) * mix(vec3(0.96, 1.0, 1.04), vec3(1.05, 0.98, 0.88), pc.b) * (0.4 + 0.8 * pc.r); // 마른 자갈밭의 밝기를 옛 자갈에 맞추고, 빛깔은 누런 모래색이 아닌 잿빛으로 (#31)
			pstone *= 0.55 + 0.45 * smoothstep(0.15, 0.6, pc.g); // 돌 사이의 틈은 그늘지고 잔자갈이 어둡다
			pstone *= 0.85 + 0.3 * n1; // 물결에 쓸려 모인 곳마다 조금씩 다른 빛
			// 젖은 띠: 물결이 닿는 곳은 짙고(물이 돌에 스며 빛을 덜 흩는다), 그 위로 축축한 띠가 옅어진다.
			// 이 해변은 낮아서 자갈의 절반이 물보다 0.31 m 아래 높이에 있다: 높이로 0.1~0.3 m가 물가에서 몇 m의 띠가 된다.
			// 띠의 위 끝은 물결이 밀려온 자국이라 들쭉날쭉하다. (처음의 0~0.1 m는 폭이 1~2 m뿐이고 옅어서 젖은 띠로 보이지 않았다. #29)
			float reach = (texture(noise_a, p * 0.11).r - 0.5) * 0.16 + (n3 - 0.5) * 0.06;
			float wet2 = 1.0 - smoothstep(0.07, 0.20, wpos.y - reach);
			float damp = 1.0 - smoothstep(0.16, 0.42, wpos.y - reach);
			pstone *= mix(vec3(1.0), vec3(0.76, 0.75, 0.72), damp) * mix(vec3(1.0), vec3(0.52, 0.51, 0.47), wet2);
			// 물이 높을 때 닿은 줄: 밀려와 마른 해초가 띄엄띄엄 끊긴 검은 갈색 줄로 남는다 (해변 위쪽 끝의 중앙값 0.53 m 아래)
			float wl = wpos.y - (0.42 + (n2 - 0.5) * 0.12);
			float wrack = exp(-wl * wl / 0.0008) * smoothstep(0.45, 0.65, texture(noise_b, p * 0.6 + 0.2).r * 0.7 + n4 * 0.5) * wrack_k;
			pstone = mix(pstone, vec3(0.035, 0.026, 0.014) * (0.8 + 0.4 * n4), wrack * 0.85);
			// 밀려오는 물결: 얇은 물이 앞에 거품을 달고 자갈 위로 빠르게 올랐다가 천천히 물러나고, 지나간 자리는 잠깐 번들거린다.
			// 물의 판은 평평해서 땅 위로 오르지 못하므로 땅의 칠로 그린다. 높이로 정해서 물가의 굴곡을 그대로 따른다 (#32, Claude가 정한 결정)
			film = 0.0;
			gloss = 0.0;
#ifndef REFLECT_PASS
			if (swash_h > 0.0 && sp.r > 0.02 && wpos.y < 0.12 && wpos.y > -0.12 * swash_under && cam_d < 80.0 && snow_amount < 0.99) {
				float sfade = (1.0 - smoothstep(45.0, 80.0, cam_d)) * (1.0 - snow_amount);
				// 물속의 자갈은 물의 판이 덮는다. 칠이 물속까지 내려가면 물빛이 두 번 겹친 초록 띠가 생기고, 칠이 끝나는 12 cm 깊이에서
				// 자갈이 도로 나타났다 (#32)
				sfade *= max(smoothstep(-0.004, 0.0, wpos.y), swash_under);
				float ph = fract(TIME / swash_t + p.x * 0.021 + texture(noise_a, p * 0.012).r * 1.3); // 자리마다 다른 때에 밀려온다
				float amp = swash_h * (0.35 + 1.3 * texture(noise_a, p * 0.045 + 0.3).r);
				float up = smoothstep(0.0, 0.34, ph);
				float back = smoothstep(0.34, 1.0, ph);
				float lace = texture(noise_b, p * 0.35).r * 0.7 + texture(noise_b, p * 1.3).r * 0.4;
				float run = amp * up * (1.0 - back) + (texture(noise_b, p * 0.55 + 0.13).r - 0.5) * 0.014 * up * (1.0 - back);
				float fd = run - wpos.y; // 이 자리에 덮인 물의 두께
				film = smoothstep(0.0, 0.006, fd) * smoothstep(0.0, 0.12, ph) * (1.0 - smoothstep(0.88, 1.0, ph)) * sfade;
				gloss = max(film, smoothstep(0.0, 0.008, amp * up - wpos.y) * (1.0 - smoothstep(0.45, 0.95, ph)) * sfade);
				float front = smoothstep(-0.001, 0.003, fd) * (1.0 - smoothstep(0.007, mix(0.030, 0.016, back), fd));
				float froth = front * smoothstep(0.50, 0.80, lace + front * 0.17) * up * mix(1.0, 0.25, back) * (1.0 - smoothstep(0.85, 1.0, ph)) * sfade;
				// 얇은 거품은 돌의 꼭대기를 비켜 틈을 따라 고인다: 돌의 틈(pc.g)과 고운 얼룩으로 성긴 그물을 만든다 (#32)
				if (froth_net > 0.0 && front > 0.002) {
					float dens = 0.70 * sqrt(front) * up * mix(1.0, 0.45, back) * smoothstep(0.32, 0.95, lace + front * 0.17) * (1.0 - smoothstep(0.85, 1.0, ph)) * sfade;
					float gap = clamp(0.5 + (0.52 - pc.g) * 0.9 + (texture(noise_b, p * 3.9 + 0.4).r - 0.5) * 1.3, 0.0, 1.0);
					float fs = mix(0.16, 0.50, smoothstep(0.006, 0.035, max(length(dFdx(p)), length(dFdy(p)))));
					froth = mix(froth, smoothstep(1.0 - dens - fs, 1.0 - dens + fs, gap), froth_net);
				}
				pstone *= mix(1.0, 0.86, gloss);
				pstone = mix(pstone, swash_water, film * 0.36 * smoothstep(0.0, 0.035, fd));
				pstone = mix(pstone, swash_foam, froth * 0.78);
				gloss *= 1.0 - froth;
			}
#endif
			grav_col = mix(grav_col * mix(1.0, 0.62, wet), pstone, peb_on);
			wet = mix(wet, wet2, peb_on);
			near_col = mix(near_col, grav_col, sp.r);
		}
		// 바위(구운 층과 가파른 곳): 세 방향에서 읽어서 가파른 면에서도 무늬가 늘어나지 않게 하고, 편마암의 결과 갈라진 틈,
		// 벽면을 타고 흐른 물의 검은 줄, 지의류의 점, 굴곡을 넣는다. 평평한 턱에는 풀과 이끼가 앉는다. (처음에는 위에서 내려다본
		// 좌표로만 읽어서, 곶과 등성이의 가파른 면이 매끈한 잿빛 반죽처럼 보였다.) (#30, Claude가 정한 결정)
		rk = smoothstep(0.24, 0.42, slope + (n3 - 0.5) * 0.12);
		rw = max(sp.g * (1.0 - 0.65 * sp.a * smoothstep(25.0, 60.0, cam_d)), rk);
		vec3 rock_c = rock;
		rock_n = nw;
		if (rw > 0.002 && w_near > 0.002) {
			vec3 tb = pow(abs(nw), vec3(4.0));
			tb = tri_cut(tb / (tb.x + tb.y + tb.z));
			float r1 = tri3(noise_a, wpos, tb, 0.18);
			float r2 = tri3(noise_b, wpos, tb, 0.9);
			float r3 = tri3(noise_b, wpos, tb, 3.7);
			rock_c = mix(rock * 0.90, rock * 1.26, smoothstep(0.25, 0.8, r1 * 0.7 + r2 * 0.4)) * mix(1.0, 0.84 + 0.32 * r3, mix(1.0, 0.45, joint_on));
			rock_c *= 1.0 + 0.07 * sin(dot(wpos, vec3(0.35, 1.0, 0.2)) * 3.1 + r2 * 7.0);
			float c1 = tri3(noise_b, wpos, tb, 0.33);
			float c2 = tri3(noise_b, wpos, tb, 0.81);
			float crack = max(1.0 - smoothstep(0.0, 0.028, abs(c1 - 0.5)), (1.0 - smoothstep(0.0, 0.02, abs(c2 - 0.5))) * 0.6);
			rock_c *= 1.0 - 0.55 * crack;
			float bs = tb.x + tb.z + 1e-4;
			float st = (texture(noise_b, vec2(wpos.z * 0.45, wpos.y * 0.07)).r * tb.x + texture(noise_b, vec2(wpos.x * 0.45, wpos.y * 0.07)).r * tb.z) / bs;
			rock_c *= 1.0 - 0.22 * smoothstep(0.56, 0.74, st) * (1.0 - smoothstep(0.55, 0.85, nw.y));
			// 큰 얼룩: 고른 잿빛이면 시멘트를 바른 벽처럼 보인다. 이끼가 얇게 앉은 자리와 녹물이 밴 자리가 1~5 m 크기로 섞인다 (#30)
			float a1 = tri3(noise_a, wpos + 7.3, tb, 0.11);
			float a2 = tri3(noise_b, wpos + 3.1, tb, 0.29);
			float gr = smoothstep(0.48, 0.70, a1 * 0.6 + a2 * 0.5) * rock_age;
			float ru = smoothstep(0.52, 0.72, (1.0 - a1) * 0.6 + a2 * 0.5) * rock_age;
			rock_c = mix(rock_c, rock_c * vec3(0.80, 0.90, 0.62), gr * 0.85);
			rock_c = mix(rock_c, rock_c * vec3(1.12, 0.94, 0.74), ru * 0.6);
			// 벽의 층: 1.5~3 m마다 조금 밝고 어두운 띠가 비스듬히 지나간다 (쪼개진 턱)
			float strata = texture(noise_b, vec2((wpos.x + wpos.z) * 0.03, wpos.y * 0.33 + r1 * 0.6)).r;
			rock_c *= 0.88 + 0.24 * smoothstep(0.3, 0.7, strata);
			// 판과 틈 (rock_joints.gdshaderinc), 틈과 턱에 고인 흙에서 풀과 이끼가 난다
			vec2 jb = vec2(0.47, 0.0);
			float jw = joint_on * (1.0 - smoothstep(0.72, 0.95, nw.y) * 0.75);
			vec3 jd = rock_joints(wpos, nw, jb);
			rock_c *= mix(1.0, clamp(1.0 + (jb.x - 0.47) * 3.6, 0.3, 1.25), jw);
			rock_c = mix(rock_c, mix(g * 0.75, moss_floor, 0.45), clamp(jb.y * 1.7, 0.0, 1.0) * smoothstep(0.3, 0.6, r1) * 0.8 * jw);
			float ls = tri3(noise_b, wpos, tb, 7.3);
			rock_c = mix(rock_c, vec3(0.56, 0.56, 0.49) * (0.85 + 0.3 * r3), smoothstep(0.64, 0.72, ls) * smoothstep(0.35, 0.65, r2) * 0.45);
			// 평평한 턱: 흙이 고여 풀과 이끼가 앉는다
			// 좁은 턱이 맨바위로 남으면 그늘진 벽 앞에서 볕을 받아 하얀 날개처럼 떠 보였다
			float ledge = smoothstep(0.66, 0.84, nw.y + (r2 - 0.5) * 0.25) * smoothstep(0.16, 0.36, r1 + r3 * 0.3);
			rock_c = mix(rock_c, mix(g * 0.8, moss_floor * (0.8 + 0.4 * r3), 0.5), ledge);
			vec3 tx = vec3(0.0);
			if (tb.x > 0.0) tx = (texture(detail_normal, wpos.zy * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.zy * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
			vec3 ty = vec3(0.0);
			if (tb.y > 0.0) ty = (texture(detail_normal, wpos.xz * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.xz * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
			vec3 tz = vec3(0.0);
			if (tb.z > 0.0) tz = (texture(detail_normal, wpos.xy * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.xy * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
			float bk = rock_bump * mix(1.0, 0.55, joint_on);
			tx = vec3(tx.xy * bk + nw.zy, nw.x);
			ty = vec3(ty.xy * bk + nw.xz, nw.y);
			tz = vec3(tz.xy * bk + nw.xy, nw.z);
			rock_n = normalize(tx.zyx * tb.x + ty.xzy * tb.y + tz.xyz * tb.z);
			rock_n = normalize(rock_n - (jd - rock_n * dot(jd, rock_n)) * jw * joint_nk);
		}
		near_col = mix(near_col, rock_c, sp.g * (1.0 - 0.65 * sp.a * smoothstep(25.0, 60.0, cam_d)));

		// 마당: 벽 둘레는 처마에서 떨어지는 물에 젖은 검은 흙이고, 문 앞과 길은 밟혀서 흙과 자갈이 드러난다
		yard = 0.0;
		grav = 0.0;
		if (house_half.x > 0.1) {
			vec2 d0 = p - house.xy;
			vec2 l = vec2(d0.x * house.z - d0.y * house.w, d0.x * house.w + d0.y * house.z);
			float dh = length(max(abs(l) - house_half, 0.0));
			float wetw = 1.0 - smoothstep(0.5, 1.5 + n3 * 0.9, dh);
			float door = 1.0 - smoothstep(1.3, 2.8 + n2, length(p - path_a));
			yard = max(wetw, door * 0.92);
			float pb = door < 0.002 ? 0.0 : smoothstep(0.52, 0.68, texture(noise_b, p * 3.1).r) * smoothstep(0.3, 0.6, texture(noise_b, p * 0.5 + 0.2).r);
			grav = door * pb;
			near_col = mix(near_col, soil * (0.7 + 0.6 * n4), yard);
			near_col = mix(near_col, gravel * (0.75 + 0.5 * n4), grav * 0.85);
		}
		// 길: 밟혀서 드러난 흙. 가장자리는 풀이 들쭉날쭉 파고들고, 덜 밟힌 자리에는 짧은 풀이 남는다. 울타리 밑은 그늘지고 축축하다 (#18)
		vec3 fg = texture(farm_tex, clamp(suv, 0.0, 1.0)).rgb * path_k;
		trod = 0.0;
		furrow = 0.0;
		// 이랑의 줄(0.7 m)이 화소 몇 개보다 좁아지면 고른 색으로 바꾼다. 그대로 그리면 먼 밭에 소용돌이 같은 물결무늬가 생긴다(모아레, 사용자가
		// 0.1.76에서 찾음). row_w는 화소 하나가 덮는 줄의 몫이다. 봄의 먼 밭은 비껴 봐서 싹이 흙을 가리므로 고른 색도 싹 쪽에 둔다 (#33)
		float row_w = length(vec2(dFdx(p.y), dFdy(p.y))) * 1.4286;
		rows = 1.0 - smoothstep(row_k * 0.45, row_k, row_w);
		mud = 0.0;
		puddle = 0.0;
		du1 = p * 0.4167;
		du2 = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p * 0.35 + vec2(0.21, 0.58);
		dsel = 0.0;
		if (fg.r + fg.g + fg.b > 0.004) {
			float pu = (1.0 - fg.r) * 3.0;
			float ragged = pu + (n3 - 0.5) * 0.75 + (n4 - 0.5) * 0.5;
			trod = 1.0 - smoothstep(0.62, 1.12, ragged);
			trod *= mix(1.0, smoothstep(0.30, 0.52, n2 * 0.6 + n3 * 0.4), 0.55 * smoothstep(0.1, 0.8, pu));
			float grit = 0.0;
			vec3 pc2 = path_col;
			if (trod > 0.0 && (dirt_on <= 0.5 || trod <= 0.003)) { // 아래의 흙 그림이 덮는 자리에서는 셈하지 않는다 (#26)
				grit = smoothstep(0.56, 0.74, texture(noise_b, p * 3.1).r) * smoothstep(0.35, 0.6, texture(noise_b, p * 0.5 + 0.2).r);
				pc2 = path_col * (0.72 + 0.56 * n4) * (0.86 + 0.28 * n3);
				pc2 = mix(pc2, gravel * (0.75 + 0.5 * n4), grit * 0.7);
				pc2 *= mix(0.86, 1.0, smoothstep(0.0, 0.5, pu)); // 가운데가 더 다져져 짙다
			}
			if (dirt_on > 0.5 && trod > 0.003) {
				// 두 번(돌려서 크기를 달리해) 읽고, 큰 얼룩마다 한쪽을 골라 되풀이가 덜 보이게 한다
				dsel = smoothstep(0.46, 0.54, texture(noise_a, p * 0.11 + 0.2).r);
				vec3 dc = mix(texture(dirt_col, du1, dirt_bias).rgb, texture(dirt_col, du2, dirt_bias).rgb, dsel);
				// 발이 닿는 두 줄은 다져져 돌이 묻히고, 가운데 등과 가장자리에는 돌이 드러난다
				float track = smoothstep(0.16, 0.36, pu) * (1.0 - smoothstep(0.58, 0.82, pu));
				float lay = smoothstep(0.03, 0.20, dc.g) * mix(1.0, 0.45, track);
				vec3 sc = dirt_soil * (0.42 + 1.05 * dc.r) * (0.80 + 0.40 * n3) * mix(1.0, 0.90, track);
				sc *= mix(1.0, 0.74, smoothstep(0.56, 0.72, n2) * (1.0 - 0.4 * n4)); // 물기가 남은 자리는 짙다
				vec3 st = gravel * vec3(1.03, 1.0, 0.95) * (0.30 + 0.85 * dc.g);
				pc2 = mix(sc, st, lay) * (0.55 + 0.50 * dc.b);
				// 가운데에 풀이 남은 구간. 눈길에서는 두 줄이 바퀴 자국처럼 보여서 겨울에는 거의 없앤다
				trod *= 1.0 - 0.80 * (1.0 - 0.9 * snow_amount) * path_strip(p) * (1.0 - smoothstep(0.10, 0.34, pu + (n3 - 0.5) * 0.3 + (n4 - 0.5) * 0.2));
			}
			near_col = mix(near_col, near_col * 0.72, (1.0 - smoothstep(0.0, 0.35, abs(ragged - 1.12))) * 0.8 * step(0.01, fg.r)); // 길섶 풀의 그늘
			near_col = mix(near_col, pc2, trod);
			grav = max(grav, trod * grit);
			// 텃밭은 이랑을 지어 갈았고, 돼지우리는 진흙이다
			float inpen = step(pen.x, p.x) * step(p.x, pen.z) * step(pen.y, p.y) * step(p.y, pen.w);
			float till = smoothstep(0.25, 0.7, fg.g + (n3 - 0.5) * 0.4);
			furrow = till * (1.0 - inpen);
			float ridge = 0.5 + 0.5 * sin(p.y * 8.976 + (n2 - 0.5) * 1.2) * rows;
			vec3 till_col = soil * 1.25 * (0.7 + 0.6 * n4) * mix(1.0, 0.62 + 0.62 * ridge, 1.0 - inpen);
			if (autumn_amount + spring_amount > 0.001) {
				float litter = smoothstep(0.40, 0.62, n3 * 0.5 + n4 * 0.5);
				till_col = mix(till_col, vec3(0.225, 0.156, 0.074) * (0.7 + 0.6 * n4), autumn_amount * mix(0.30, 0.75, litter) * (1.0 - inpen));
				// 싹은 고르게 나지 않는다: 줄마다 성긴 자리가 있고, 멀리서는 앞 이랑의 싹이 뒤 이랑의 흙을 가린다
				float full = smoothstep(0.35, 0.95, ridge) * mix(1.0, 0.55 + 0.9 * n4, 0.6);
				// 줄을 지운 먼 밭이 고른 연두색 한 장이 되지 않게, 이랑을 따라 길게 늘인 얼룩(싹이 성긴 자리)을 둔다.
				// 얼룩은 텍스처라서 멀어지면 밉맵이 알아서 고르게 만든다
				float thin = texture(noise_b, vec2(p.x * 0.011, p.y * 0.075)).r * 0.6 + texture(noise_b, vec2(p.x * 0.05 + 0.3, p.y * 0.21)).r * 0.4;
				float even = mix(0.40, 0.70, smoothstep(25.0, 70.0, cam_d)) * mix(mix(0.35, 0.72, smoothstep(28.0, 60.0, cam_d)), mix(1.35, 1.14, smoothstep(28.0, 60.0, cam_d)), smoothstep(0.34, 0.66, thin)); // 비껴 본 얼룩은 가로로 눌려 붓 자국이 되므로 멀수록 옅게
				float sprout = mix(even, full, rows) * mix(0.10, 1.0, smoothstep(12.0, 25.0, cam_d));
				till_col = mix(till_col, vec3(0.105, 0.150, 0.040) * (0.7 + 0.6 * n3), spring_amount * 0.62 * sprout * (1.0 - inpen));
			}
			near_col = mix(near_col, till_col, till);
			// 돼지우리의 진흙 웅덩이: 돼지가 뒹구는 큰 웅덩이 하나와 발자국에 고인 작은 물. 물 둘레의 진흙은 젖어 짙다 (#20)
			if (inpen > 0.5) {
				float wd = 1.0 - length(p - wallow.xy) / max(wallow.z, 0.01);
				// 가장자리는 발굽에 이겨져 들쭉날쭉하다. 물은 흙탕이라 속이 비치지 않고, 군데군데 진흙이 솟아 있다
				float n5 = texture(noise_a, p * 0.31 + 0.4).r;
				float pf = wd * 1.1 + (n5 - 0.5) * 1.6 + (n3 - 0.5) * 0.45 + (n4 - 0.5) * 0.25;
				mud = till * smoothstep(-1.1, 0.0, pf);
				puddle = till * smoothstep(0.24, 0.48, pf) * smoothstep(-0.30, -0.05, wd);
				near_col = mix(near_col, near_col * vec3(1.20, 1.04, 0.86), till); // 우리의 흙은 거름이 섞여 누런 갈색이다
				near_col *= mix(1.0, 0.58, mud) * (0.78 + 0.44 * smoothstep(0.35, 0.65, texture(noise_b, p * 1.3).r));
				near_col = mix(near_col, vec3(0.045, 0.034, 0.022), puddle * 0.8);
			}
			near_col *= 1.0 - 0.38 * smoothstep(0.72, 0.98, fg.b);
			yard = max(yard, max(trod * 0.9, till));
		}
		// 가파른 곳은 바위가 드러난다
		near_col = mix(near_col, rock_c, rk);
		near_col *= mix(0.82 + 0.36 * n4, 1.0, rw); // 위에서 내려다본 잔 얼룩은 가파른 바위에서 세로로 늘어나므로 뺀다
		// 겨울: 풀은 마르고, 밟히지 않은 땅과 바위의 턱에 눈이 쌓인다. 물결이 닿는 해변과 길, 우리의 진흙에는 남지 않는다 (#33)
		snw = 0.0;
		if (snow_amount > 0.001 && w_near > 0.002) {
			float ly = dot(near_col, vec3(0.30, 0.59, 0.11));
			near_col = mix(near_col, ly * vec3(1.34, 1.02, 0.62), snow_amount * 0.85 * (1.0 - rw) * (1.0 - sp.r) * (1.0 - yard));
			float up = smoothstep(0.60, 0.84, nw.y + (n3 - 0.5) * 0.22 + (n2 - 0.5) * 0.14);
			// 좁은 턱과 벼랑의 가장자리: 바람에 쓸려 얇고, 바위가 들쭉날쭉 드러난다
			vec2 lu = (p - ledge_rect.xy) / ledge_rect.zw;
			if (lu.x > 0.0 && lu.y > 0.0 && lu.x < 1.0 && lu.y < 1.0) {
				float le = textureLod(ledge_edge, lu, 0.0).r;
				float ln = texture(noise_b, p * 0.61 + 0.17).r * 0.6 + texture(noise_b, p * 1.9).r * 0.4;
				up *= 1.0 - 0.92 * smoothstep(-0.12, 0.12, le * 1.6 + 0.08 - ln);
			}
			// 얇게 덮인 자리: 마른 풀과 흙이 군데군데 비친다
			float thinly = smoothstep(0.22, 0.44, n2 * 0.55 + n3 * 0.30 + n4 * 0.15);
			float swept = smoothstep(0.34, 0.72, wpos.y + (n2 - 0.5) * 0.35 + (n3 - 0.5) * 0.15);
			// 발로 밟은 눈길: 흙이 드러난 자리와 다져진 눈이 1~2 m 얼룩으로 섞인다
			float packed = smoothstep(0.36, 0.60, texture(noise_a, p * 0.23 + 0.6).r * 0.65 + n3 * 0.35);
			float worn = clamp(max(trod * mix(0.96, 0.22, packed), yard * mix(0.72, 0.12, furrow)) + max(mud, puddle), 0.0, 1.0); // 갈아 둔 밭과 텃밭에는 고르게 쌓인다
			snw = snow_amount * up * mix(0.45, 1.0, thinly) * swept * (1.0 - worn);
			// 이랑의 등에는 눈이 얇고 골에는 깊다
			vec3 sc = SNOW_COL * (0.84 + 0.24 * n1) * (0.94 + 0.12 * n4);
			near_col = mix(near_col, sc, snw);
			near_col *= mix(vec3(1.0), vec3(0.70, 0.66, 0.61), snow_amount * trod * mix(0.9, 0.55, packed)); // 밟힌 길은 눈이 녹아 질척하고, 다져진 눈에는 흙이 묻는다
		}

		// 물체의 밑동에 고이는 그늘 (world.gd의 _feet, #21): 돌과 기둥, 벽의 밑은 하늘이 가려 어둡고 축축하다. 눈은 빛을 되비춰 덜 어둡다
		vec2 ftuv = (p - feet_rect.xy) / feet_rect.zw;
		if (feet_rect.z > 1.0 && w_near > 0.0 && min(ftuv.x, ftuv.y) > 0.0 && max(ftuv.x, ftuv.y) < 1.0) {
			float ft = texture(feet_tex, ftuv).r * (0.72 + 0.56 * n4);
			near_col *= 1.0 - feet_k * smoothstep(0.05, 1.0, ft) * mix(1.0, 0.55, snw);
		}

	}
	if (w_near < 1.0) { // 가까운 격자의 안쪽(화면의 대부분)에서는 먼 산의 칠을 셈하지 않는다 (#26)
		// ---- 먼 산: pipeline/terrain/bake.py가 구운 상세 지도(far_map, 2 m/화소)의 굴곡과 숲으로 칠한다.
		// 지도 밖(2 km 너머)은 메시의 높이와 경사로 칠한다.
		float f1 = texture(noise_a, p * 0.0021).r;
		float h = wpos.y;
		vec2 fuv = (p - far_rect.xy) / far_rect.zw;
		vec2 fe = min(fuv, 1.0 - fuv) * far_rect.zw;
		w_map = smoothstep(0.0, 200.0, min(fe.x, fe.y));
		vec4 fm = texture(far_map, clamp(fuv, 0.0, 1.0));
		vec2 fxz = fm.rg * 2.0 - 1.0;
		fn = normalize(mix(nw, vec3(fxz.x, sqrt(max(1.0 - dot(fxz, fxz), 0.0)), fxz.y), w_map));
		// 무늬와 재료를 가르는 법선은 상세 지도를 몇 단계 거친 mip(10 m 남짓 둘레)에서 읽는다. 원본의 법선은 2 m 화소마다
		// 크게 오르내려서, 이것으로 세 방향의 비율과 풀과 바위, 눈을 가르면 2 m 화소를 따라 무늬가 바뀌어 계단 모양의
		// 네모 조각이 생겼다(wall 장면). 빛은 원본의 법선으로 받아 벽의 결을 남긴다. (Claude가 정한 결정)
		vec4 fms = texture(far_map, clamp(fuv, 0.0, 1.0), 2.0);
		vec2 fxs = fms.rg * 2.0 - 1.0;
		fns = normalize(mix(nw, vec3(fxs.x, sqrt(max(1.0 - dot(fxs, fxs), 0.0)), fxs.y), w_map));
#ifdef DEEP_PASS
		// 물 밑의 깊은 바닥 (#26): 어떤 무늬도 진흙색(아래의 h < -2)에 덮이므로 셈하지 않는다. 물에 가려 거의 보이지 않지만,
		// 물가의 얕은 띠에서는 시선이 여기까지 닿아서 색과 빛은 그대로 둔다. (한 가지 색으로 칠하면 물가의 띠가 최대 62/255 어두워졌다)
		far_col = vec3(0.12, 0.11, 0.09) * mix(1.0, clamp(0.8 + mix(0.0, (fms.b - 0.5) * 16.0, w_map) * 0.06, 0.62, 1.0), w_map);
		far_col *= (1.0 - cloud_shadow(wpos) * smoothstep(90.0, 220.0, cam_d) * cloud_shadow_k) * far_light;
#else
		// 빙하가 깎은 벽은 45~65도라서, 위에서 내려다본 좌표로 노이즈를 읽으면 무늬가 세로로 늘어나 번져 보였다.
		// 벽의 결과 얼룩은 세 방향(동서를 보는 면, 땅, 남북을 보는 면)으로 읽어 법선으로 섞는다. (Claude가 정한 결정)
		vec2 vr = p - VIEW_C;
		float vd = max(length(vr), 1.0);
		float vw = view_on * smoothstep(view_r0, view_r0 + 130.0, vd);
		vec2 vq = vec2(atan(vr.x, vr.y), h / vd);
		vec2 vqx = dFdx(vq);
		vec2 vqy = dFdy(vq);
		vqx.x -= TAU * round(vqx.x / TAU); // 북쪽에서 방위각이 한 바퀴 넘어가는 자리
		vqy.x -= TAU * round(vqy.x / TAU);
		float f2 = far_tex(noise_a, wpos, fns, vq, vqx, vqy, vw, 0.0093, 0.5);
		float f3 = far_tex(noise_b, wpos, fns, vq, vqx, vqy, vw, 0.041, 0.0);
		fslope = 1.0 - fns.y;
		// 비탈의 갈비뼈가 위에서 아래까지 같은 굵기로 이어지면, 해를 비껴 받을 때 한 방향으로 쓸린 붓 자국으로 보인다.
		// 얼룩마다 굴곡을 덜어서 줄을 끊는다. 눈금은 벽을 옆에서 본 세 방향 노이즈다 (#30)
		rib = smoothstep(0.36, 0.62, far_tex(noise_a, wpos, fns, vq, vqx, vqy, vw, 0.0061, 0.7) * 0.6 + far_tex(noise_b, wpos, fns, vq, vqx, vqy, vw, 0.017, 0.3) * 0.4);
		float cav = mix(0.0, (fms.b - 0.5) * 16.0, w_map); // 둘레보다 높으면(갈비뼈) +, 낮으면(골) - (m)
		float tl = tree_line + (f1 - 0.5) * 160.0;
		float cover_old = (1.0 - smoothstep(tl - 40.0, tl + 40.0, h)) * (1.0 - smoothstep(0.36, 0.48, slope + (f3 - 0.5) * 0.15));
		float cover = mix(cover_old, fm.a, w_map);

		// 숲: 가문비와 소나무의 짙은 갓 사이에 자작나무의 밝은 무리가 섞이고, 갓마다 해를 받는 쪽이 밝다
		// 가을에는 자작나무의 무리가 벽에 주황 얼룩으로 드러나고, 히스와 산버들이 붉게 물든다. 봄에는 연둣빛이 돈다
		vec3 hgreen = season_green(heath_green, f3, 0.85);
		vec3 hdry = heath;
		if (autumn_amount > 0.001) hdry = mix(heath, dot(heath, vec3(0.30, 0.59, 0.11)) * vec3(1.70, 0.78, 0.34), autumn_amount * 0.75);
		float fcrown = 0.5;
		vec3 conifer = mix(spruce, pine, smoothstep(0.3, 0.8, f3));
		float fcrown2 = 0.5;
		vec3 forest = vec3(0.0);
		if (cover > 0.15) { // 숲이 없는 비탈과 벼랑에서는 갓을 셈하지 않는다 (#26)
			fcrown = far_tex(noise_b, wpos, vec3(0.0, 1.0, 0.0), vq, vqx, vqy, vw, 0.19, 0.0);
			fcrown2 = far_tex(noise_b, wpos, vec3(0.0, 1.0, 0.0), vq, vqx, vqy, vw, 0.083, 0.31);
			float birch = smoothstep(0.6, 0.85, f2 * 0.6 + texture(noise_a, p * 0.031).r * 0.6);
			forest = mix(conifer, season_birch(birch_col, f2), birch * mix(0.6, 0.85, autumn_amount));
			// 갓 하나하나는 멀리서 한 점보다 작으므로, 밝고 어두운 차이를 작게 둔다(얼룩무늬로 보이지 않게)
			forest *= mix(0.78, 1.1, smoothstep(0.25, 0.8, fcrown * 0.7 + fcrown2 * 0.45));
			// 숲의 가장자리는 듬성하다: 나무 사이로 바닥(히스와 바위)이 비친다
			thin = smoothstep(0.15, 0.6, cover) * mix(0.85, 1.0, smoothstep(0.35, 0.6, fcrown));
			// 숲의 나무(impostor.gdshader)가 서는 곳의 땅은 갓 사이로 보이는 숲 바닥이다: 갓의 그늘이라 어둡다
			forest *= mix(1.0, 0.68, w_map * smoothstep(0.3, 0.8, cover));
		}

		// 바위 벽: 편마암의 잿빛에 녹물의 갈색 얼룩, 골에는 물이 흘러 젖은 검은 줄, 갈비뼈에는 밝은 지의류
		vec3 cl = cliff * (0.78 + 0.4 * f3) * mix(0.9, 1.08, f2);
		if (thin < 1.0) { // 갓이 모두 덮은 숲에서는 바위의 색이 쓰이지 않는다 (#26)
			float strata = texture(noise_b, vec2(p.x * 0.004 + p.y * 0.002, h * 0.045)).r;
			cl *= 0.86 + 0.24 * strata;
			cl = mix(cl, rust, smoothstep(0.55, 0.8, far_tex(noise_a, wpos, fns, vq, vqx, vqy, vw, 0.017, 0.2)) * 0.45);
			float streak = texture(noise_b, vec2(p.x * 0.06 + p.y * 0.03, h * 0.0035)).r;
			float wetline = smoothstep(-0.5, -2.5, cav) * 0.7 + smoothstep(0.62, 0.8, streak) * 0.45;
			cl = mix(cl, cliff * 0.42, clamp(wetline, 0.0, 0.85));
		}
		cl = mix(cl, lichen_col, smoothstep(0.6, 2.4, cav) * 0.25 * (1.0 - rib_soft * rib * 0.7));
		// 덜 가파른 턱에는 풀과 히스가 앉는다
		vec3 ground_far = mix(hdry * (0.8 + 0.4 * f3), hgreen * (0.85 + 0.3 * f2), smoothstep(0.4, 0.7, f2));
		ground_far = mix(ground_far, hgreen * 1.1, (1.0 - smoothstep(tl - 200.0, tl, h)) * 0.6);
		// 농장에서 가까운 낮은 비탈은 잿빛 히스가 아니라 숲 바닥의 이끼와 풀이다. 가까운 격자의 칠과 이어진다 (#30)
		homely = (1.0 - smoothstep(110.0, 210.0, length(p))) * (1.0 - smoothstep(45.0, 85.0, h));
		ground_far = mix(ground_far, season_green(mix(mix(floor_lo, floor_hi, f3), needle_col, smoothstep(0.45, 0.75, f2) * 0.5), f2, 0.6), homely * 0.85);
		forest = mix(forest, ground_far * 0.85, homely * 0.8); // 가까이서는 갓의 색이 아니라 나무 밑의 땅이 보인다
		gw = (1.0 - smoothstep(0.28, 0.46, fslope + (f3 - 0.5) * 0.1)) * 0.9;
		// 벼랑의 판과 틈: 벽을 옆에서 본 그림을 크기를 달리해 두 번(128 m와 410 m) 읽는다. 물에 비친 그림에는 넣지 않는다
		cliff_d = vec3(0.0);
		cliff_w = 0.0;
		float cliff_ledge = 0.0; // 벼랑의 턱: 여름에는 풀이, 겨울에는 눈이 앉는다
#ifndef REFLECT_PASS
		cliff_w = cliff_on * (1.0 - w_near) * smoothstep(0.10, 0.34, fslope);
		if (cliff_w > 0.01) {
			vec2 bt = vec2(0.0);
			if (vw < 0.999) {
				vec2 sw2 = pow(abs(fns.xz) + 1e-4, vec2(3.0));
				sw2 /= (sw2.x + sw2.y);
				vec2 ua = vec2(p.y, -h) / 128.0;
				vec2 ub = vec2(p.x, -h) / 128.0;
				vec4 ca = texture(cliff_map, ua, cliff_bias) * 0.5 + texture(cliff_map, ua * 0.312 + 0.37, cliff_bias) * 0.5;
				vec4 cb = texture(cliff_map, ub + 0.21, cliff_bias) * 0.5 + texture(cliff_map, ub * 0.312 + 0.63, cliff_bias) * 0.5;
				vec2 ga = (ca.rg * 2.0 - 1.0) * 2.4 * sw2.x; // 두 크기를 더한 기울기 (한 장의 폭은 ±1.2)
				vec2 gb = (cb.rg * 2.0 - 1.0) * 2.4 * sw2.y;
				cliff_d = vec3(gb.x, ga.y + gb.y, ga.x);
				bt = ca.ba * sw2.x + cb.ba * sw2.y;
			}
			if (vw > 0.001) {
				// 농장에서 바라본 방향: 가로는 시선에 수직인 쪽, 세로는 위
				float gb0 = exp2(cliff_bias);
				vec2 k1 = vec2(34.0 / TAU, -VIEW_R / 128.0);
				vec2 k2 = vec2(11.0 / TAU, -VIEW_R / 128.0 * 0.312);
				vec4 cv = textureGrad(cliff_map, vq * k1, vqx * k1 * gb0, vqy * k1 * gb0) * 0.5 + textureGrad(cliff_map, vq * k2 + 0.37, vqx * k2 * gb0, vqy * k2 * gb0) * 0.5;
				vec2 gv = (cv.rg * 2.0 - 1.0) * 2.4;
				vec2 side_v = vec2(vr.y, -vr.x) / vd;
				cliff_d = mix(cliff_d, vec3(side_v.x * gv.x, gv.y, side_v.y * gv.x), vw);
				bt = mix(bt, cv.ba, vw);
			}
			cliff_d /= 1.0 + length(cliff_d) * cliff_soft; // 가장 센 굴곡을 누른다: 해를 받는 턱이 흰 점선으로 떴다
			cl *= mix(1.0, clamp(1.0 + (bt.x - 0.47) * 3.4, 0.35, 1.7), cliff_tk * cliff_w);
			cliff_ledge = bt.y * cliff_w;
			cl = mix(cl, hgreen * 0.9, clamp(bt.y * 1.6, 0.0, 1.0) * 0.55 * cliff_w * (1.0 - smoothstep(tl, tl + 300.0, h)));
		}
#endif
		// 농장을 둘러싼 비탈의 벼랑은 50~90 m 앞에 있는데도 먼 벽의 칠(판 하나가 128 m)로 그려져 흙을 문지른 벽처럼 보였다.
		// 가까운 격자의 바위와 같은 판과 틈(19 m와 5.3 m), 같은 색으로 잇는다. 가까운 격자가 끝나는 z -70 m의 이음매도 사라진다 (#30, Claude가 정한 결정)
#ifndef REFLECT_PASS
		close_w = close_on * (1.0 - smoothstep(95.0, 150.0, cam_d)) * smoothstep(0.22, 0.36, fslope + (f3 - 0.5) * 0.10);
		if (close_w > 0.01) {
			vec2 jb = vec2(0.47, 0.0);
			vec3 jd = rock_joints(wpos, fns, jb);
			float r1 = far_tex(noise_a, wpos, fns, vq, vqx, vqy, 0.0, 0.11, 0.21);
			float r2 = far_tex(noise_b, wpos, fns, vq, vqx, vqy, 0.0, 0.43, 0.0);
			vec3 rc = mix(rock * 0.90, rock * 1.26, smoothstep(0.25, 0.8, r1 * 0.6 + r2 * 0.5));
			rc = mix(rc, rc * vec3(0.80, 0.90, 0.62), smoothstep(0.48, 0.70, r1 * 0.6 + f3 * 0.5) * 0.85 * rock_age);
			rc = mix(rc, rc * vec3(1.12, 0.94, 0.74), smoothstep(0.52, 0.72, (1.0 - r1) * 0.6 + f3 * 0.5) * 0.6 * rock_age);
			rc *= clamp(1.0 + (jb.x - 0.47) * 3.6, 0.3, 1.25);
			// 틈과 턱에 고인 흙에는 이끼와 풀이 앉는다
			rc = mix(rc, mix(hgreen, moss_floor, 0.45) * (0.8 + 0.4 * r2), clamp(jb.y * 1.7, 0.0, 1.0) * smoothstep(0.3, 0.6, r1) * 0.8);
			cl = mix(cl, rc / max(far_light, 0.1), close_w);
			gw *= 1.0 - 0.85 * close_w;
			cliff_d = mix(cliff_d, jd, close_w);
			cliff_w = mix(cliff_w, 1.0, close_w);
		}
#endif
		// 덤불과 너덜: 나무 사이의 비탈이 흐린 얼룩뿐이면 붓으로 문지른 그림처럼 보인다. 2~6 m의 덤불(윗머리는 밝고 밑은 그늘)과
		// 흩어진 돌을 벽을 마주 보는 방향에서 찍는다 (#30, Claude가 정한 결정)
#ifndef REFLECT_PASS
		if (far_clump > 0.0 && (gw > 0.002 || thin > 0.002)) {
			float g1 = far_tex(noise_b, wpos, fns, vq, vqx, vqy, vw, 0.115, 0.13);
			// 1.3 m 위: 덤불의 윗머리와 밑을 가른다
			float g1u = far_tex(noise_b, wpos + vec3(0.0, 1.3, 0.0), fns, vq + vec2(0.0, 1.3 / VIEW_R), vqx, vqy, vw, 0.115, 0.13);
			float g2 = far_tex(noise_b, wpos, fns, vq, vqx, vqy, vw, 0.27, 0.57);
			float bush = smoothstep(0.50, 0.60, g1 * 0.72 + g2 * 0.28);
			float lit = clamp((g1 - g1u) * 5.0, -1.0, 1.0);
			vec3 bushc = mix(mix(hgreen, season_birch(hgreen, g2), autumn_amount * 0.6), conifer, 0.45) * (0.72 + 0.42 * lit);
			ground_far = mix(ground_far, bushc, bush * 0.75 * far_clump * (1.0 - smoothstep(tl, tl + 260.0, h)));
			float stone = smoothstep(0.60, 0.68, g2) * smoothstep(0.45, 0.62, f3) * (1.0 - bush);
			ground_far = mix(ground_far, cliff * 1.25, stone * 0.6 * far_clump);
			forest *= mix(1.0, 0.72 + 0.56 * smoothstep(0.35, 0.65, g1 * 0.6 + g2 * 0.4), far_clump * 0.8);
		}
#endif
		vec3 hi = mix(cl, ground_far, gw);
		far_col = mix(hi, forest, thin);
		// 물가의 띠: 젖은 바위와 자갈, 해초의 갈색
		shore_band = 1.0 - smoothstep(0.6, 3.0 + f3 * 3.0, h);
		far_col = mix(far_col, mix(gravel * 0.5, vec3(0.20, 0.17, 0.10), smoothstep(0.4, 0.7, f3) * 0.6) * (0.8 + 0.4 * f3), shore_band);
		// 물 밑은 어두운 진흙
		far_col = mix(far_col, vec3(0.12, 0.11, 0.09), 1.0 - smoothstep(-2.0, 0.0, h));
		// 눈: 높고 덜 가파른 곳과, 높은 골짜기
		float sh = h + (f1 - 0.5) * 220.0 + (f3 - 0.5) * 60.0 - cav * 25.0;
		sn = smoothstep(snow_line - 60.0, snow_line + 60.0, sh);
		sn *= 1.0 - smoothstep(0.42, 0.66, fslope - min(cav, 0.0) * 0.04);
		if (snow_amount > 0.001) {
			// 겨울에는 물가까지 눈이 덮인다. 벼랑은 턱과 금에만 얹혀서 바위가 드러나고, 숲은 갓 사이의 바닥이 희다 (#33)
			float ws = 1.0 - smoothstep(0.24, 0.50, fslope + (f3 - 0.5) * 0.24 - clamp(cav, -2.0, 2.0) * -0.02);
			ws = max(ws, clamp(cliff_ledge * 2.8, 0.0, 1.0) * 0.9 * (1.0 - smoothstep(0.62, 0.86, fslope)));
			ws *= mix(1.0, 0.42 + 0.35 * smoothstep(0.4, 0.62, fcrown * 0.6 + fcrown2 * 0.4), thin);
			ws *= smoothstep(1.0, 4.0, h + (f3 - 0.5) * 3.0);
			sn = max(sn, snow_amount * ws);
			float lf = dot(far_col, vec3(0.30, 0.59, 0.11));
			far_col = mix(far_col, lf * vec3(1.16, 1.02, 0.80), snow_amount * 0.6 * (1.0 - thin * 0.6));
		}
		far_col = mix(far_col, snow_col * (0.86 + 0.14 * f3) * mix(0.82, 1.0, smoothstep(-2.0, 1.0, cav)), sn);
		// 골은 빛이 덜 든다
		far_col *= mix(1.0, clamp(0.8 + cav * 0.06, 0.62, 1.0), w_map * (1.0 - sn * 0.5));
		// 갈비뼈의 등은 히스와 지의류가 얼룩져 끊긴다: 해를 비껴 받는 비탈에서 등마다 이어진 흰 줄이 녹아 흐른 자국처럼 보였다 (#30)
		far_col *= mix(1.0, mix(rib_dk, 1.0, smoothstep(0.42, 0.62, f3 * 0.6 + f2 * 0.4)), smoothstep(0.1, 1.2, cav) * w_map * (1.0 - sn));

		// 폭포: 세 갈래로 갈라졌다 모이는 물줄기가 아래로 흐르고, 바닥에서는 물보라로 퍼진다
		wfall = 0.0;
		if (wf.w > 0.0 && abs(p.x - wf.x) < 40.0 && h < wf.w + 5.0 && h > -2.0 && p.y > wf.y - 30.0 && p.y < wf.z + 30.0) {
			float ht = clamp(h / wf.w, 0.0, 1.0); // 0은 물, 1은 위 끝
			// 굽이: 짧은 굽이(0.006)와 센 흰빛이 겹쳐 번개처럼 꺾여 보여서, 굽이를 길고 얕게 한다 (#30, Claude가 정한 결정)
			float meander = (textureLod(noise_a, vec2(h * 0.0028, 0.31), 3.0).r - 0.5) * 9.0;
			float wl = p.x - wf.x + meander;
			float width = mix(13.0, 5.5, sqrt(ht)) * (1.0 + 0.55 * spring_amount - 0.35 * snow_amount); // 눈 녹은 물로 봄에 불어나고, 겨울에는 가늘다
			float d0 = abs(wl);
			// 물줄기 다섯: 위 끝에서는 한 줄기이고, 턱에 부딪힐 때마다 갈라져 저마다 다른 굵기로 흩어졌다 모인다.
			// 처음에는 굵기가 고른 세 줄기라 흰 끈을 붙인 것처럼 보였다. (#30, Claude가 정한 결정)
			float spread = smoothstep(0.98, 0.62, ht) * (0.55 + 0.75 * texture(noise_a, vec2(h * 0.0045, 0.7)).r);
			float body = 0.0;
			for (int k = 0; k < 5; k++) {
				float fk = float(k);
				// 갈래의 자리는 흐린 밉맵에서 읽는다: 고운 단계의 잔 요철이 줄기에 갈고리 같은 가로 획을 냈다 (#30)
				float o = (textureLod(noise_b, vec2(h * (0.0013 + 0.0005 * fk), 0.13 + 0.19 * fk), 3.5).r - 0.5) * 3.4 * width * spread;
				float g = textureLod(noise_b, vec2(h * 0.0036 + 0.37 * fk, 0.55 + 0.11 * fk), 2.0).r;
				float w1 = width * mix(0.10, 0.34, g) * mix(1.0, 0.62, step(0.5, fk));
				float a1 = (1.0 - smoothstep(0.0, w1 * 1.15, abs(wl - o))) * mix(1.0, smoothstep(0.32, 0.62, g), step(0.5, fk));
				body = max(body, a1);
			}
			// 떨어지는 물의 결: 세로로 긴 가닥이 빠르기를 달리해 내려온다
			float flow = texture(noise_b, vec2(wl * 0.20, h * 0.0036 + TIME * 0.13)).r;
			float flow2 = texture(noise_b, vec2(wl * 0.50 + 0.4, h * 0.0085 + TIME * 0.29)).r;
			float fall = smoothstep(0.28, 0.72, flow * 0.55 + flow2 * 0.5);
			float veil = (1.0 - smoothstep(width * 0.2, width * 1.25, d0)) * 0.12;    // 둘레에 흩날리는 물안개
			float sp1 = 1.0 - smoothstep(0.0, 0.07, ht);
			float spray = sp1 * sp1 * (1.0 - smoothstep(width * 0.2, width * 1.6, d0)) * 0.28;
			// 벼랑 아래의 비탈에서는 떨어지지 않고 바위 사이로 흘러내린다: 물줄기가 바위와 나무에 가려 끊기고, 흰빛도 옅다
			float casc = 1.0 - smoothstep(0.34, 0.50, ht);
			body *= mix(1.0, mix(0.30, 0.85, smoothstep(0.36, 0.62, texture(noise_b, vec2(wl * 0.03 + 0.6, h * 0.013)).r)), casc);
			wfall = clamp(body * mix(0.45, 1.0, fall) + veil * (0.4 + 0.6 * flow) + spray * (0.55 + 0.45 * flow), 0.0, 0.96);
			wfall *= 1.0 - smoothstep(0.92, 1.0, ht); // 위 끝은 흐리게 시작한다
			// 물줄기 둘레의 바위는 젖어서 어둡고 나무가 없다
			float wetz = 1.0 - smoothstep(width * 0.6, width * 2.4, d0);
			far_col = mix(far_col, cliff * 0.38, wetz * 0.55 * (1.0 - sn) * (1.0 - wfall));
			far_col = mix(far_col, vec3(0.74, 0.78, 0.80), wfall);
		}

		// 구름의 그늘: 해를 가리는 구름이 산을 지나간다. 가까운 곳(주인공 둘레)에는 넣지 않는다.
		float cshade = cloud_shadow(wpos) * smoothstep(90.0, 220.0, cam_d);
		far_col *= 1.0 - cshade * cloud_shadow_k;

		far_col *= mix(far_light, 1.12, snow_amount * sn); // 숲과 바위를 누르는 값(far_light)을 눈에까지 곱하면 겨울 산이 잿빛이 된다 (#33)
#endif
	}
	vec3 col = mix(far_col, near_col, w_near);
	ALBEDO = col;
	float near_rough = mix(mix(mix(0.96, 0.85, max(rk, sp.g)), mix(0.78, 0.93, max(trod, furrow)), yard), mix(0.7, 0.42, peb_on), wet * sp.r);
	near_rough = mix(near_rough, 0.92, sp.r * peb_on * (1.0 - wet) * 0.6); // 마른 자갈은 윤이 없다: 낮은 해를 마주 보면 두드린 쇠처럼 번들거렸다
	near_rough = mix(mix(near_rough, 0.62, mud), 0.24, puddle);
	near_rough = mix(near_rough, 0.16, gloss * sp.r);
	near_rough = mix(near_rough, SNOW_ROUGH, snw);
	ROUGHNESS = mix(mix(mix(0.95, 0.72, sn), 0.4, wfall), near_rough, w_near);
	// 풀밭은 잎이 빛을 흩어서 비껴 봐도 하늘을 비추지 않는다. 기본값(0.5)이면 풀잎이 끝나는 32 m 밖의 땅이 하늘빛을 얹어서
	// 모래밭처럼 허옇게 떠 보였다. 풀잎(0.08)에 맞춘다. (#31)
	float grassy = w_near * (1.0 - max(sp.r, max(sp.g, rk))) * (1.0 - yard) * mix(0.45, 1.0, smoothstep(6.0, 24.0, cam_d));
	// 바위도 거칠어서 하늘을 거의 비추지 않는다. 0.5면 그늘진 벽이 푸르스름하게 뜨고, 해를 비껴 받는 먼 벽에 흰 줄이 졌다 (#30)
	float spec0 = mix(mix(0.18, 0.5, max(sn, wfall)), mix(0.5, 0.25, rw), w_near);
	SPECULAR = mix(spec0, mead_spec, max(grassy, (1.0 - w_near) * gw * homely));
	// 밟혀 다져진 마른 흙(길, 마당, 우리, 텃밭)도 0.5면 해를 마주 볼 때 하늘을 비춰 콘크리트처럼 허옇게 뜬다. 젖은 진흙과 웅덩이만 비춘다 (#23)
	SPECULAR = mix(SPECULAR, 0.18, w_near * yard * (1.0 - sp.r) * (1.0 - max(puddle, mud * 0.45)));
	SPECULAR = mix(SPECULAR, 0.20, film * sp.r * w_near); // 얇은 물이 하늘을 물의 판보다 밝게 비추면 둘이 만나는 자리에 줄이 진다 (#32)
	// 윤만 덜면 하늘빛을 되비추던 몫이 빠져 젖은 돌처럼 어두워진다. 그만큼 돌의 색을 밝힌다 (독립 평가)
	float dry_peb = w_near * sp.r * peb_on * (1.0 - wet) * (1.0 - film) * (1.0 - snw);
	SPECULAR = mix(SPECULAR, 0.26, dry_peb);
	// 물에 잠긴 돌은 물과 빛을 꺾는 정도가 비슷해서 번들거리지 않고, 물이 빛을 흩어 굴곡도 옅다 (#32)
	float sunk = w_near * sp.r * peb_on * smoothstep(0.0, -0.03, wpos.y) * (1.0 - swash_under);
	SPECULAR *= 1.0 - sunk;
	ALBEDO *= 1.0 + 0.24 * dry_peb;
	SPECULAR = mix(SPECULAR, SNOW_SPEC, max(snw * w_near, snow_amount * sn * (1.0 - w_near)));
	// 폭포의 흰 물은 그늘에서도 조금 밝다 (물보라가 하늘빛을 흩뿌린다)
	EMISSION = vec3(0.10, 0.11, 0.12) * day_tint * wfall * (1.0 - w_near);
	EMISSION += near_col * vec3(1.0, 0.92, 0.74) * rock_fill * w_near * rw * (1.0 - 0.6 * clamp(nw.y, 0.0, 1.0));
	// 먼 곳은 상세 지도의 기울기로 빛을 받는다(메시는 멀수록 성기다)
	// 벼랑에서는 늘어난 상세 지도의 기울기를 반쯤 무르게 하고, 벼랑의 그림의 기울기를 더한다
	float ck = cliff_w * (1.0 - gw * 0.65) * (1.0 - thin * 0.6) * (1.0 - sn * 0.7) * (1.0 - wfall);
	vec3 fnr = normalize(mix(fn, nw, rib_soft * rib * w_map));
	vec3 fnsr = normalize(mix(fns, nw, rib_soft * rib * w_map));
	vec3 fnc = normalize(mix(fnr, fnsr, max(0.45 * ck, wall_sm * smoothstep(0.12, 0.34, fslope))));
	// 멀면 굴곡이 화소보다 작아지고, 해를 비껴 받는 비탈에서 점점이 번쩍인다. 600 m부터 약하게 한다
	float cfar = mix(1.0, cfar_lo, smoothstep(600.0, 1400.0, cam_d));
	fnc = normalize(fnc - (cliff_d - fnc * dot(cliff_d, fnc)) * ck * cliff_nk * cfar);
	vec3 nfar = normalize(mix(normalize(mix(nw, rock_n, rw)), fnc, 1.0 - w_near));
	NORMAL = normalize((VIEW_MATRIX * vec4(nfar, 0.0)).xyz);
	NORMAL_MAP = texture(detail_normal, p * 0.9).rgb;
	NORMAL_MAP_DEPTH = mix(0.25, mix(0.7, 1.4, max(max(bare, rk), max(grav, sp.r))) * (1.0 - 0.8 * rw), w_near);
	// 짧은 풀의 굴곡: 풀밭인 곳에만 넣는다
	float tw = turf_w * w_near * (1.0 - max(max(sp.r, sp.g), max(sp.a, sp.b))) * (1.0 - bare) * (1.0 - yard) * (1.0 - rk);
	if (tw > 0.01) {
		vec2 h1 = texture(turf_nrm, tu1, turf_bias).rg * 2.0 - 1.0;
		vec2 h2 = mat2(vec2(0.6, -0.8), vec2(0.8, 0.6)) * (texture(turf_nrm, tu2, turf_bias).rg * 2.0 - 1.0);
		// 해가 낮으면 굴곡의 한쪽은 볕을 정면으로 받고 다른 쪽은 까매져서, 마른 풀밭이 산호 껍질처럼 보였다. 실제 풀은 볕이 잎을 뚫고
		// 옆으로 퍼져서 낮은 해에도 그렇게 갈라지지 않는다 (#31, Claude가 정한 결정)
		vec2 hn = mix(h1, h2, tsel) * turf_nk * mix(turf_low, 1.0, smoothstep(0.10, 0.50, sun_dir.y));
		NORMAL_MAP = mix(NORMAL_MAP, vec3(hn, sqrt(max(1.0 - dot(hn, hn), 0.05))) * 0.5 + 0.5, tw);
		NORMAL_MAP_DEPTH = mix(NORMAL_MAP_DEPTH, 1.0, tw);
	}
	NORMAL_MAP_DEPTH *= 1.0 - 0.8 * floor_calm * pside * sp.a * (1.0 - rw); // 위에서 본 굴곡도 비탈에서는 늘어난다
	NORMAL_MAP_DEPTH *= 1.0 - 0.97 * puddle; // 고인 물은 평평하다
	// 이랑의 굴곡
	if (furrow > 0.01) {
		float fs = cos(p.y * 8.976 + (n2 - 0.5) * 1.2) * 0.55 * furrow * rows * (1.0 - smoothstep(10.0, 40.0, cam_d));
		vec3 fnm = NORMAL_MAP * 2.0 - 1.0;
		fnm.y += fs; // BINORMAL이 -z를 본다
		NORMAL_MAP = normalize(fnm) * 0.5 + 0.5;
		NORMAL_MAP_DEPTH = mix(NORMAL_MAP_DEPTH, 1.0, furrow);
	}
	// 길바닥의 굴곡: 박힌 돌과 부스러진 흙 (#31)
	float dw = trod * dirt_on * w_near * (1.0 - smoothstep(dirt_fade * 0.35, dirt_fade, cam_d));
	if (dw > 0.01) {
		vec2 g1 = texture(dirt_nrm, du1, dirt_bias).rg * 2.0 - 1.0;
		vec2 g2 = mat2(vec2(0.8, -0.6), vec2(0.6, 0.8)) * (texture(dirt_nrm, du2, dirt_bias).rg * 2.0 - 1.0);
		vec2 g = mix(g1, g2, dsel) * dirt_nk;
		NORMAL_MAP = mix(NORMAL_MAP, vec3(g, sqrt(max(1.0 - dot(g, g), 0.05))) * 0.5 + 0.5, dw);
		NORMAL_MAP_DEPTH = mix(NORMAL_MAP_DEPTH, 1.0, dw);
	}
	// 자갈의 굴곡: 둘째 판은 돌려 읽었으므로 기울기를 되돌린다. 멀면 돌이 화소보다 작아져 반짝이므로 흐린다 (#31)
	float pw = sp.r * peb_on * w_near * (1.0 - smoothstep(peb_fade * 0.35, peb_fade, cam_d)) * (1.0 - rk);
	if (pw > 0.01) {
		vec2 g1 = texture(peb_nrm, pu1, peb_bias).rg * 2.0 - 1.0;
		vec2 g2 = texture(peb_nrm, pu2, peb_bias).rg * 2.0 - 1.0;
		g2 = mat2(vec2(0.8, -0.6), vec2(0.6, 0.8)) * g2;
		vec2 g = mix(g1, g2, psel) * peb_nk;
		vec3 pn = vec3(g, sqrt(max(1.0 - dot(g, g), 0.05))) * 0.5 + 0.5;
		NORMAL_MAP = mix(NORMAL_MAP, pn, pw);
		NORMAL_MAP_DEPTH = mix(NORMAL_MAP_DEPTH, 1.0, pw);
	}
	NORMAL_MAP_DEPTH *= 1.0 - 0.55 * sunk;
	NORMAL_MAP_DEPTH *= 1.0 - (0.35 * gloss + 0.5 * film) * sp.r; // 얇은 물이 돌의 굴곡을 덮는다
	// 눈은 풀과 자갈의 굴곡을 덮는다: 바람이 만든 완만한 둔덕(1~3 m)만 남긴다 (#33)
	if (snw > 0.01) {
		vec2 s1 = texture(detail_normal, p * 0.16).rg * 2.0 - 1.0;
		vec2 s2 = texture(detail_normal, p * 0.55 + 0.3).rg * 2.0 - 1.0;
		vec2 sg = s1 * 0.30 + s2 * 0.16;
		NORMAL_MAP = mix(NORMAL_MAP, vec3(sg, sqrt(max(1.0 - dot(sg, sg), 0.05))) * 0.5 + 0.5, snw);
		NORMAL_MAP_DEPTH = mix(NORMAL_MAP_DEPTH, 1.0, snw);
	}
	float hz = haze_amount(wpos, CAMERA_POSITION_WORLD);
	ALBEDO *= 1.0 - hz;
	SPECULAR *= 1.0 - hz;
	float lit = 1.0;
#ifdef FAR_SUN
	// 먼 벽에는 산의 그늘이 지고, 마당에서 해가 진 뒤에도 위쪽에는 볕이 남는다 (#39). 가까운 땅의 볕은 엔진의 빛 하나가 맡는다.
	lit = mix(mtn_lit(wpos), 1.0, w_near);
	if (far_sun.r > 0.0005) {
		vec3 fsn = NORMAL_MAP * 2.0 - 1.0;
		fsn.z = sqrt(max(0.0, 1.0 - dot(fsn.xy, fsn.xy)));
		vec3 fn = normalize(mix(NORMAL, TANGENT * fsn.x + BINORMAL * fsn.y + NORMAL * fsn.z, NORMAL_MAP_DEPTH));
		float nl = max(dot(fn, (VIEW_MATRIX * vec4(sky_sun, 0.0)).xyz), 0.0);
		EMISSION += ALBEDO * far_sun.rgb * nl * lit * (1.0 - w_near);
	}
#endif
#ifdef NEAR_SUN
	lit = ridge_lit(wpos);
#endif
#if defined(FAR_SUN) || defined(NEAR_SUN)
	v_lit = lit;
	v_f0 = 0.16 * SPECULAR * SPECULAR;
#endif
	EMISSION = mix(EMISSION, haze_rgb(wpos, CAMERA_POSITION_WORLD, lit), hz);
	if (review_mask > 0.5) {
		int cn = RM_GROUND;
		if (max(rk, sp.g * (1.0 - 0.65 * sp.a * smoothstep(25.0, 60.0, cam_d))) > 0.5) cn = RM_NEAR_ROCK;
		else if (sp.r > 0.5 && grav < 0.5) cn = RM_GRAVEL;
		int cf = RM_HEATH;
		if (wfall > 0.4) cf = RM_WATERFALL;
		else if (sn > 0.5) cf = RM_SNOW;
		else if (shore_band > 0.5) cf = RM_SHORE;
		else if (thin > 0.5) cf = RM_FAR_FOREST;
		else if (gw < 0.45) cf = RM_CLIFF;
		ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0;
		EMISSION = rm_color(w_near > 0.5 ? cn : cf);
	}
}

#if defined(FAR_SUN) || defined(NEAR_SUN)
// 엔진의 셈(diffuse_burley, schlick_ggx)을 그대로 옮기고, 직사광에만 산의 그늘을 곱한다 (#39)
float fs_pow5(float x) { float a = 1.0 - x; float b = a * a; return b * b * a; }

void light() {
	vec3 H = normalize(VIEW + LIGHT);
	float nl = clamp(dot(NORMAL, LIGHT), 0.0, 1.0);
	float nv = max(dot(NORMAL, VIEW), 1e-4);
	float nh = clamp(dot(NORMAL, H), 0.0, 1.0);
	float lh = clamp(dot(LIGHT, H), 0.0, 1.0);
	float at = ATTENUATION * (LIGHT_IS_DIRECTIONAL ? v_lit : 1.0);
	float fd = 2.0 * lh * lh * ROUGHNESS - 0.5;
	DIFFUSE_LIGHT += LIGHT_COLOR * (nl / PI * (1.0 + fd * fs_pow5(nv)) * (1.0 + fd * fs_pow5(nl))) * at;
	float ag = ROUGHNESS * ROUGHNESS;
	float d0 = nh * ag;
	float k = ag / max(1.0 - nh * nh + d0 * d0, 1e-7);
	float D = k * k / PI;
	float V = 0.5 / max(mix(2.0 * nl * nv, nl + nv, ag), 1e-5);
	float F = v_f0 + (clamp(v_f0 * 50.0, 0.0, 1.0) - v_f0) * fs_pow5(lh);
	SPECULAR_LIGHT += LIGHT_COLOR * (nl * D * V * F) * SPECULAR_AMOUNT * at;
}
#endif
