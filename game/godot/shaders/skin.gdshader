// 식구의 살과 눈 (#44, #54, #55). 엔진의 기본 재질로는 볕 든 쪽이 하얗게 날아가고 눈구멍이 새까매서, 사용자가 "아내 얼굴이 뭐랄까 좀
// creepy 해 보여"라고 했다. 살은 빛이 속으로 번져서 그늘과의 경계가 부드럽고 붉다. 그 번짐을 여기서 셈한다.
// 그림자 지도는 읽지 않는다. 나뭇잎 그림자의 흐린 가장자리가 살에 반점으로 찍혀서, 값을 맞출 때마다 낮과 저녁이 번갈아 나빠졌다.
// 대신 코와 턱과 머리카락이 스스로 드리우는 그늘은 정점 색에 구워 둔 원뿔(pipeline/people/occlude.py)로, 나무와 집의 그늘은
// 얼굴 전체에 하나인 값(shade, people.gd)으로 셈한다. (Claude가 정한 결정)
shader_type spatial;
render_mode specular_schlick_ggx, shadows_disabled;

uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tone = vec3(0.64, 0.605, 0.585);        // 그림의 살빛에 섞인 스튜디오의 빛을 뺀다
uniform float satur = 1.12;
uniform float satur_dark = 0.74;                    // 눈썹, 눈꺼풀, 입술처럼 어두운 곳. 화면의 대비가 어두운 색을 짙게 해서, 그대로 두면 주황빛이 된다
uniform vec2 satur_at = vec2(0.12, 0.42);            // 어두운 곳의 채도에서 밝은 곳의 채도로 넘어가는 밝기. 화면은 어두운 살을 주황빛으로 짙게, 밝은 살을 창백하게 만든다
uniform vec3 hair_tone = vec3(0.80);                // 두피의 머리카락은 hair.gdshader와 같은 빛으로 그린다
uniform vec3 dense = vec3(1.0);                     // 살에 그린 머리카락은 비스듬히 볼수록 겹쳐 보여 촘촘하다. 그때 살에 곱하는 색. 옆이마가 맨살로 보여 얼굴이 넓었다
uniform bool marked = true;                         // 그림의 투명도에 자리가 적혀 있는가: 0.5는 살, 크면 머리카락, 작으면 눈구멍
uniform vec3 wrap = vec3(0.46, 0.28, 0.22);         // 볕이 그늘 쪽으로 번지는 만큼. 붉은빛이 가장 멀리 번진다
uniform vec3 sun = vec3(0.74, 0.675, 0.65);         // 볕을 받은 살이 하얗게 날아가지 않게 누르는 몫
uniform float shade = 1.0;                          // 이 자리에 볕이 드는 몫 (people.gd가 때마다 넣는다)
#include "res://shaders/turn.gdshaderinc"
uniform mat3 to_rest = mat3(1.0);                   // 세계의 방향을 고개를 돌리기 전의 방향으로 (people.gd)
uniform float fill = 0.0;                           // 땅과 옷에서 되비친 빛 (people.gd가 때마다 넣는다)
uniform float under = 1.0;                          // 코 밑, 윗입술, 턱 밑처럼 아래를 보는 살은 땅과 가슴에서 되비친 빛을 더 받는다
uniform float under_from = 2.0;                       // 그림에서 턱선이 시작하는 가로 자리(머리의 그림은 아래쪽이 오른쪽이다). 눈두덩과 코 밑에는 닿지 않게 한다
uniform vec3 under_tint = vec3(1.0);                 // 아래를 보는 살에는 땅의 누런 되비침만 닿아 적갈색이 된다. 그만큼 되돌리는 색조
uniform vec3 fill_color = vec3(1.0, 0.86, 0.72);
uniform float lift = 1.6;                           // 눈구멍에 더하는 되비친 빛
uniform float calm = 0.45;                          // 눈두덩의 붉은 번짐을 줄이는 정도. 눈썹 밑의 그늘에 붉은빛만 들어 적갈색 얼룩이 졌다 (#55)
uniform float portrait = 0.0;                       // 해의 방향을 얼굴의 앞쪽으로 당기는 정도. 머리 위의 해가 눈구멍과 볼 밑에 짙은 그늘을 지워서 사진과 다른 사람으로 보였다
uniform vec3 key = vec3(0.22, 0.42, 0.88);          // 앞빛의 방향: 얼굴의 왼쪽, 위, 앞 (고개를 돌리기 전의 방향)
uniform float key_view = 0.0;                       // 앞빛을 고개가 아니라 보는 쪽에 고정하는 정도. 1이면 어느 각도에서 보아도 사진을 찍을 때처럼 빛이 카메라의 곁에서 든다
uniform float side_dim = 0.0;                       // 옆과 뒤에서 볼 때 해의 빛을 줄이는 정도. 사진과 영상에서도 고개를 옆으로 돌리면 얼굴이 어두워진다
uniform vec2 fall = vec2(0.0);                       // 카메라에서 볼 때 빛의 반대쪽(화면의 왼쪽)을 보는 면이 어두워지는 정도 [2의 거듭제곱으로 어두워지는 양, 시작하는 면의 가로 방향]. 영상에서는 고개를 돌리면 얼굴의 앞면이 그늘로 들어가는데, 이 그늘이 없으면 얼굴이 납작하고 넓어 보인다
uniform vec3 fall_tint = vec3(1.0);                  // 그렇게 어두워지는 양의 빛깔마다의 몫. 고르게 어둡히면 화면의 대비 때문에 볼과 입술이 붉어진다
uniform vec2 fall_neck = vec2(2.0, 1.0);             // 목에서는 덜 어두워지게 한다 [그림에서 목이 시작하는 가로 자리, 목에서의 몫]
uniform vec4 ear = vec4(0.0);                        // 그림에서 왼쪽 귀의 자리 [가운데 u, v, 반지름 u, v]. 0이면 없다. 귀에는 영상에서 온 그늘이 이미 그려져 있고 굴곡이 많아서, 면의 방향으로 셈하는 그늘이 주황과 파랑의 얼룩으로, 구운 그늘이 앞 가장자리의 검은 줄로 나타났다. 귀에서는 둘 다 뺀다
uniform float ear_other = 0.0;                       // 오른쪽 귀의 가운데 u가 왼쪽과 다른 만큼. v는 그림의 가운데에 대칭이다
uniform vec4 ear_flat = vec4(0.0);                   // 귀의 면을 한 방향으로 펴서 빛을 고르게 셈하는 정도와, 그 방향(고개를 돌리기 전, 왼쪽 귀). 굴곡의 그늘은 그림에 이미 있어서, 면마다 다시 셈하면 중간 밝기는 주황, 밝은 곳은 흰색으로 갈라진다
uniform float ear_satur = 0.0;                        // 귀의 채도. 밝기에 따라 채도를 바꾸면 얕은 그늘마다 색이 갈라져서 한 값을 쓴다. 0이면 살과 같게 한다
uniform float white_out = 0.0;                      // 흰자의 눈꼬리 쪽에 지는 그늘. 없으면 흰자가 고르게 하얘서 부릅뜬 눈빛이 된다
uniform float glint_side = 0.0;                       // 비스듬히 볼수록 눈에 맺힌 빛을 줄이는 정도
uniform vec2 glint_turn = vec2(0.0);                  // 맺힌 빛은 정면에서만 보인다: 카메라가 얼굴의 앞에 있는 정도(1이 정면)가 앞의 값이면 없고, 뒤의 값이면 다 보인다. 0이면 쓰지 않는다
uniform vec4 veil = vec4(0.0);                        // 비스듬히 보면 각막이 둘레를 비춰 눈동자가 잿빛으로 덮인다: 색과 짙은 정도. glint_turn의 범위를 함께 쓴다
uniform float iris_turn = 0.0;                        // 비스듬히 볼 때 눈동자를 줄이는 몫. 원본 영상은 고개를 돌리면 눈동자를 실제보다 작게 그렸다
uniform vec4 eye_ball = vec4(0.0);                   // 눈동자를 공 위에 그린다: 그림의 가로와 세로 반지름, 공의 반지름, 정점 색의 x에 적은 깊이의 눈금(mm). 0이면 그림을 밀어서 움직인다
uniform float glint_soft = 0.35;                      // 맺힌 빛의 가장자리가 흐려지기 시작하는 자리. 작을수록 부드럽다
uniform float gloss = 1.0;                            // 살이 해와 하늘을 비추는 정도
uniform float gloss_sun = 0.0;                        // 1이면 해가 카메라의 맞은편에 있을 때 살이 햇빛을 비추지 않는다. 0이면 portrait가 앞으로 돌려 놓은 빛으로 셈해서, 해를 등진 턱 밑과 어깨 위가 빛난다
uniform float dull = 0.0;                             // 입안처럼 어두운 살이 하늘을 비추지 않게 한다. 위를 보는 입술 안쪽이 잿빛 띠로 떠 보였다
uniform float eye_dim = 0.0;                        // 옆에서 볼 때 눈알을 어둡게 하는 정도. 눈꺼풀과 속눈썹이 흰자를 가려 그늘지는 몫이다
uniform vec2 eye_side = vec2(0.12, 0.78);           // 눈알을 다 어둡게 하는 방향과 그대로 두는 방향 (카메라 쪽이 얼굴 앞과 이루는 각의 코사인)
uniform float wide = 0.0;                             // 앞빛이 옆과 아래까지 감싸는 정도. 0이면 턱의 아래 가장자리가 빛을 못 받아 적갈색 띠로 남는다
uniform float soft_key = 0.7;                       // 앞빛에서 스스로 가린 그늘을 옅게 하는 정도
uniform float ao = 0.45;                            // 스스로 가린 몫이 하늘빛을 줄이는 정도
uniform vec4 eye_rect = vec4(0.0);                  // 그림에서 눈알의 자리 (왼쪽 위, 크기). 0이면 눈이 없다
uniform float eye_up = 0.0;                         // 눈동자의 기본 높이. 위 눈꺼풀이 눈동자의 위를 덮게 시선을 이만큼(공의 반지름에 대한 비) 올려 둔다
uniform vec2 gaze = vec2(0.0);                      // 눈동자를 옮긴 만큼 (눈알의 반지름에 대한 비)
uniform vec4 lid_top = vec4(0.08, -0.36, 0.41, 0.42); // 뜬 눈의 위 가장자리: 가장 높은 곳의 x, 그 높이, 안쪽과 바깥쪽으로 내려오는 정도
uniform vec4 lid_low = vec4(0.05, 0.50, 0.09, 0.25);
// 눈매는 인물마다 다르다. 설정(look)에 적은 값을 people.gd가 넣고, 시험대의 turn/flat.glsl도 같은 이름과 식을 쓴다
uniform vec3 lid_dark = vec3(0.80, 0.50, 0.32);     // 위 눈꺼풀의 선, 그 밑에 지는 그늘, 아래 가장자리의 그늘
uniform vec2 corner = vec2(1.0);                    // 눈머리와 눈꼬리가 짙은 정도
uniform vec4 caruncle = vec4(0.0);                 // 눈머리의 붉은 살: 흰자에 곱하는 색과 세기. 비스듬히 볼 때 드러나는 눈알의 안쪽을 덮는다
// 눈에 비치는 창. 각막과 흰자를 공으로 보고 카메라 쪽 시선을 튕겨서, 그 방향에 창이 있으면 빛난다. 정면이 아니어도 눈이 젖어 보인다
uniform vec4 lamp = vec4(0.0);                      // 정면에서 볼 때 창이 있는 쪽(도, 화면의 오른쪽), 높이(도), 크기(도), 세기. 세기가 0이면 glint를 쓴다
uniform vec4 lamp_way = vec4(0.0, 0.3, 0.5, 0.0);   // 카메라가 옆으로 도는 각의 이만큼 창도 옮겨 간다, 흰자에서의 세기, 가장자리가 흐려지기 시작하는 자리, 흰자에 퍼지는 옅은 빛
uniform vec4 lamp_two = vec4(0.0);                  // 약한 창 하나 더: 옆(도), 높이(도), 크기(도), 세기. 인물의 왼쪽으로 돌면 첫 창이 눈동자를 벗어나 눈이 비어 보여서, lamp_when의 각도부터 보인다
uniform vec2 lamp_when = vec2(22.0, 36.0);
uniform vec3 cornea = vec3(5.6, 7.8, 0.47);         // 각막의 공: 눈알의 가운데에서 앞으로 나온 거리(mm), 반지름(mm), 눈동자의 반지름(눈알의 그림 안에서의 비)
uniform vec4 glint = vec4(0.0);                     // 눈동자에 맺힌 빛: 눈동자의 가운데에서 옆, 아래, 반지름, 세기. 0이면 옛 방식의 옅은 점
uniform float eye_lod = 0.0;                        // 멀리서 눈동자를 흐리게 읽는 한계. 0이면 늘 가장 큰 그림을 읽어서 눈동자가 거칠게 깨진다
uniform float soft = 0.24;                          // 그림에 이미 든 그늘(눈썹 밑, 코 옆)을 옅게 하는 정도. 게임의 빛과 겹쳐 두 번 어두워진다
uniform float eye_tone = 1.0;
uniform float hair_sheen = 1.0;                    // 살에 그린 머리카락(이마의 머리선)에 맺히는 해의 반사. 매끈한 살처럼 셈하면 해를 등질 때 허옇게 뜬다
uniform vec3 eye_deep = vec3(0.0);                  // 눈에서 가장 어두운 자리의 바탕색. 사진의 눈동자와 속눈썹 밑은 새까맣지 않다. 새까맣게 두면 눈빛이 세 보인다
uniform float eye_fill = 1.0;

varying vec4 v_open; // 빛이 열린 쪽과 벌어진 각도의 코사인. 눈알에서는 x가 왼눈(+)과 오른눈(-), y와 z가 열린 쪽의 옆과 위
varying float v_f0;
varying float v_hair;
varying float v_dip;
varying float v_ear;
varying flat float v_side;                           // 앞빛이 드는 쪽 (turn.gdshaderinc의 side_of)

// 카메라가 얼굴의 앞에 있으면 0, 옆과 뒤로 가면 1
float aside(mat4 inv_view) {
	return 1.0 - smoothstep(0.12, 0.78, (to_rest * inv_view[2].xyz).z);
}

// 눈알의 자리 q(반지름에 대한 비)에 보이는 그림의 자리. eye는 고개를 돌리기 전의 방향으로 본 카메라 쪽, deep은 눈알 가운데에서 앞으로 나온 깊이(mm).
// 모형의 눈알은 앞이 뾰족해서 그림을 그대로 붙이면 비스듬히 볼 때 눈동자가 옆으로 늘어난다. 시선이 반듯한 공에 닿는 자리를 찾아 그리고, 눈이 gaze만큼 돌아간 것을 되돌린다
vec2 rolled(vec2 q, float deep, vec3 eye) {
	vec3 p = vec3(q.x * eye_ball.x, -q.y * eye_ball.y, deep);
	float b = dot(p, eye);
	vec3 o = p - eye * b;                              // 시선에서 가운데까지의 자리. 눈알의 앞은 공보다 튀어나와서, 완전한 옆에서는 시선이 공을 비껴가 동공이 세로줄로 늘어난다. 공의 가장자리 안쪽으로 모은다
	float h = length(o);
	float r = eye_ball.z * 0.883;
	o *= h > r ? (r + (h - r) * 0.56) / h : 1.0;
	vec3 n = normalize(o + eye * sqrt(max(eye_ball.z * eye_ball.z - dot(o, o), 0.0)));
	vec2 a = -asin(clamp(gaze - vec2(0.0, eye_up), -0.9, 0.9));
	n = vec3(n.x * cos(a.x) + n.z * sin(a.x), -n.y, n.z * cos(a.x) - n.x * sin(a.x));
	return vec2(n.x, n.y * cos(a.y) + n.z * sin(a.y)) * eye_ball.z / eye_ball.xy + (n.z < 0.0 ? 0.9 : 0.0);
}

// 창이 비치는 정도. q와 deep은 rolled와 같고, eye는 카메라 쪽, side와 top은 화면의 오른쪽과 위(모두 고개를 돌리기 전의 방향). 앞의 값은 각막, 뒤의 값은 흰자
vec3 window(vec2 q, float deep, vec3 eye, vec3 side, vec3 top, vec3 lit) {
	vec3 p = vec3(q.x * eye_ball.x, -q.y * eye_ball.y, deep);
	vec2 a = asin(clamp(gaze - vec2(0.0, eye_up), -0.9, 0.9));
	vec3 mid = vec3(sin(a.x), -sin(a.y), 1.0) * cornea.x;
	float yaw = atan(eye.x, eye.z);
	vec2 l = radians(lit.xy) + vec2(yaw * lamp_way.x, 0.0);
	vec3 way = normalize(side * sin(l.x) * cos(l.y) + top * sin(l.y) + eye * cos(l.x) * cos(l.y));
	vec3 r = normalize(cross(top, way)), u = cross(way, r);
	vec3 o = vec3(0.0);
	for (int i = 0; i < 2; i++) {
		vec3 c = i == 0 ? mid : vec3(0.0);
		float rad = i == 0 ? cornea.y : eye_ball.z;
		vec3 d = p - c;
		float b = dot(d, eye);
		vec3 n = (d - eye * (b - sqrt(max(b * b - dot(d, d) + rad * rad, 0.0)))) / rad;
		vec3 m = 2.0 * dot(n, eye) * n - eye;
		vec2 h = abs(vec2(dot(m, r), dot(m, u))) / max(sin(radians(lit.z)), 1e-3);
		float far = pow(h.x * h.x * h.x + h.y * h.y * h.y, 0.3333);
		o[i] = dot(m, way) > 0.0 ? 1.0 - smoothstep(lamp_way.z, 1.0, far) : 0.0;
		if (i == 1) o.z = pow(clamp(0.5 + 0.5 * dot(m, way), 0.0, 1.0), 4.0);
	}
	return o;
}

// 카메라가 얼굴의 앞에 있는 정도. 정면이 1, 옆이 0
float ahead(mat4 inv_view) {
	return (to_rest * inv_view[2].xyz).z;
}

void vertex() {
	// 팔다리와 발에는 구워 둔 원뿔이 없다. 정점 색이 없으면 흰색으로 읽혀서, 빛이 닫힌 것으로 셈해 새까매졌다
	v_open = marked ? (COLOR * 255.0 - 128.0) / 127.0 : vec4(0.0);
	v_side = side_of(to_rest * INV_VIEW_MATRIX[2].xyz);
}

void fragment() {
	vec2 q = eye_rect.z > 0.0 ? (UV - eye_rect.xy) / eye_rect.zw * 2.0 - 1.0 : vec2(9.0);
	bool eye = max(abs(q.x), abs(q.y)) < 1.0;
	v_dip = 0.0;
	v_ear = 0.0;
	if (!eye && ear.z > 0.0) {
		vec2 e = vec2(UV.x - ear.x - (UV.y > 0.5 ? ear_other : 0.0), min(UV.y, 1.0 - UV.y) - ear.y) / ear.zw;
		v_ear = 1.0 - smoothstep(0.8, 1.2, length(e));
		vec3 side = transpose(to_rest) * normalize(vec3(ear_flat.y * (UV.y > 0.5 ? -1.0 : 1.0), ear_flat.zw));
		if (ear_flat.x > 0.0) NORMAL = normalize(mix(NORMAL, (VIEW_MATRIX * vec4(side, 0.0)).xyz, v_ear * ear_flat.x));
	}
	float away = glint_turn.y > 0.0 ? 1.0 - smoothstep(glint_turn.x, glint_turn.y, ahead(INV_VIEW_MATRIX)) : 0.0; // 비스듬히 볼수록 1
	// 눈동자는 그림을 밀어서 움직인다. 눈꺼풀의 그늘과 맺힌 빛은 눈동자를 따라가지 않으므로 여기서 그린다
	vec2 at = eye ? clamp(eye_ball.z > 0.0 ? rolled(q, (abs(v_open.x) - 0.1) / 0.9 * eye_ball.w, to_rest * (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz) : q - gaze, -0.97, 0.97) : vec2(0.0);
	at = clamp(at * (1.0 + iris_turn * away), -0.97, 0.97);
	vec2 uv = eye ? eye_rect.xy + (at * 0.5 + 0.5) * eye_rect.zw : UV;
	float lod = textureQueryLod(tex, UV).y;
	vec4 t = textureLod(tex, uv, eye ? clamp(lod, 0.0, eye_lod) : lod);
	vec3 c = t.rgb;
	float hair = marked && !eye ? clamp((t.a - 0.5) * 2.0, 0.0, 1.0) : 0.0;
	float dip = marked ? clamp((0.5 - t.a) / 0.4, 0.0, 1.0) : 0.0;
	if (eye) {
		float x = q.x * sign(v_open.x);               // 바깥쪽이 +
		vec2 a = vec2(x - lid_top.x, x - lid_low.x);
		float top = lid_top.y + a.x * a.x * (a.x < 0.0 ? lid_top.z : lid_top.w);
		float low = lid_low.y - a.y * a.y * (a.y < 0.0 ? lid_low.z : lid_low.w);
		c *= 1.0 - white_out * smoothstep(0.0, 0.6, x) * smoothstep(0.43, 0.52, length(at));
		// 옆에서 보면 정면에서는 가려진 눈알의 안쪽 면이 드러난다. 눈꺼풀의 선은 정면에서 보이는 자리에만 맞으므로, 그쪽에서는 그늘을 줄인다
		float bare = away * smoothstep(0.4, 0.75, -x);
		vec3 shut = lid_dark * (1.0 - 0.75 * bare);
		// 위 눈꺼풀과 속눈썹의 선, 그 밑에 지는 그늘. 이 그늘이 없으면 놀라서 부릅뜬 눈으로 보인다
		float up = max(q.y - top, 0.0);
		c *= 1.0 - shut.x * exp(-up * up / 0.0022);
		c *= 1.0 - shut.y * exp(-up / 0.17);
		c *= 1.0 - shut.z * exp(-max(low - q.y, 0.0) / 0.06);
		// 눈머리는 붉고 눈꼬리는 속눈썹에 가려 어둡다
		c *= mix(vec3(1.0), vec3(0.62, 0.36, 0.32), corner.x * (1.0 - 0.35 * bare) * smoothstep(0.52, 1.0, -x));
		c *= mix(vec3(1.0), caruncle.rgb, caruncle.w * smoothstep(0.60, 0.78, -x));
		c *= mix(vec3(1.0), vec3(0.34, 0.25, 0.22), corner.y * smoothstep(0.58, 1.08, x));
		float disc = length(at);
		c = mix(c, veil.rgb, veil.a * away * smoothstep(0.13, 0.22, disc) * (1.0 - smoothstep(0.32, 0.41, disc)));
		c = sqrt(c * c + eye_deep * eye_deep) * eye_tone;
		vec2 g = (q - vec2(-0.08, top + 0.17)) / vec2(0.07, 0.05);
		vec2 h = abs(q - gaze - glint.xy) / max(glint.z, 1e-3);
		if (lamp.w > 0.0) {
			vec3 look_at = to_rest * (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz, look_side = to_rest * INV_VIEW_MATRIX[0].xyz, look_top = to_rest * INV_VIEW_MATRIX[1].xyz;
			float deep = (abs(v_open.x) - 0.1) / 0.9 * eye_ball.w;
			vec3 g3 = window(q, deep, look_at, look_side, look_top, lamp.xyz);
			if (lamp_two.w > 0.0) g3.x += lamp_two.w * smoothstep(lamp_when.x, lamp_when.y, degrees(atan(look_at.x, look_at.z))) * window(q, deep, look_at, look_side, look_top, lamp_two.xyz).x;
			float iris = 1.0 - smoothstep(cornea.z * 0.94, cornea.z * 1.06, disc);
			c += lamp.w * vec3(0.90, 0.97, 1.0) * (g3.x * iris + g3.y * lamp_way.y * (1.0 - iris)) * smoothstep(0.0, 0.05, up) + lamp_way.w * vec3(0.85, 0.95, 1.0) * g3.z * (1.0 - iris) * smoothstep(0.02, 0.3, up);
		} else c += glint.w > 0.0 ? glint.w * (1.0 - glint_side * aside(INV_VIEW_MATRIX)) * (1.0 - away) * vec3(0.90, 0.97, 1.0) * (1.0 - smoothstep(glint_soft, 1.0, pow(h.x * h.x * h.x + h.y * h.y * h.y, 0.3333))) * smoothstep(0.02, 0.08, up) : vec3(0.26 * exp(-dot(g, g)));
		ROUGHNESS = 0.5;
		SPECULAR = 0.05;                              // 하늘을 비추게 두면 흰자가 뿌옇게 뜬다
		v_f0 = 0.0;
	} else {
		float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
		v_dip = calm * clamp(dip * 2.6, 0.0, 1.0);
		float vivid = mix(mix(satur_dark, satur, smoothstep(satur_at.x, satur_at.y, l)), ear_satur, ear_satur > 0.0 ? v_ear : 0.0);
		vec3 flesh = mix(vec3(l), c, vivid * (1.0 - 0.34 * v_dip)) * tone * pow(clamp(l / 0.40, 0.10, 1.0), -soft);
		c = mix(flesh, c * hair_tone, hair) * mix(vec3(1.0), dense, hair * (1.0 - smoothstep(0.30, 0.80, dot(NORMAL, VIEW))));
		ROUGHNESS = 0.62;
		SPECULAR = mix(0.30, 0.18, hair);
		v_f0 = mix(0.024, 0.008, hair);
		float shine = mix(1.0, max(smoothstep(0.03, 0.12, l), hair), dull);
		shine *= mix(gloss, 1.0, hair);
		SPECULAR *= shine;
		v_f0 *= max(shine, 0.01);                      // 0은 눈알이라는 표시라서 피한다
	}
	v_hair = hair;
	bool baked = !eye && dot(v_open.xyz, v_open.xyz) > 0.2;
	float down = clamp(-(INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y, 0.0, 1.0);
	if (!eye) c *= mix(vec3(1.0), under_tint, down * (1.0 - hair) * smoothstep(under_from, under_from + 0.02, UV.x));
	if (eye) c *= 1.0 - eye_dim * (1.0 - smoothstep(eye_side.x, eye_side.y, ahead(INV_VIEW_MATRIX)));
	if (!eye && fall.x > 0.0) c *= exp2(-fall.x * fall_tint * max(fall.y - NORMAL.x * v_side, 0.0) * (1.0 - 0.5 * hair) * mix(1.0, fall_neck.y, smoothstep(fall_neck.x, fall_neck.x + 0.05, UV.x) * (1.0 - UV2.x)) * (1.0 - v_ear));
	if (!eye) c *= turned(UV, to_rest * INV_VIEW_MATRIX[2].xyz);
	ALBEDO = c;
	EMISSION = c * mix(fill_color, vec3(0.93, 0.90, 0.89), v_dip) * fill * (eye ? eye_fill : 1.0 + lift * dip + under * down);
	AO = baked || eye ? mix(1.0, clamp(1.05 - v_open.w, 0.0, 1.0), ao) : 1.0;
	AO = mix(AO, 1.0, v_ear);
	AO_LIGHT_AFFECT = 0.0;
}

// 이 방향에서 오는 빛이 코, 턱, 머리카락에 가리지 않는 몫
float open_to(vec4 o, vec3 dir) {
	if (dot(o.xyz, o.xyz) < 0.2) return 1.0;
	return smoothstep(-0.46, 0.12, dot(normalize(o.xyz), dir) - o.w);
}

void light() {
	vec3 sunward = LIGHT;
	float nl = dot(NORMAL, sunward);
	if (portrait > 0.0 && LIGHT_IS_DIRECTIONAL) {
		// 해가 어느 쪽에 있든 얼굴에는 앞에서 드는 부드러운 빛이 남는다. 해의 색과 세기는 그대로 쓴다
		vec3 to_key = normalize(mix((VIEW_MATRIX * vec4(transpose(to_rest) * normalize(key), 0.0)).xyz, normalize(key) * vec3(v_side, 1.0, 1.0), key_view));
		sunward = normalize(mix(LIGHT, to_key, portrait));
		nl = dot(NORMAL, sunward);
	}
	vec3 wr = mix(mix(wrap, vec3(0.34), v_dip * 0.8), vec3(0.45), v_hair);
	vec3 w = max((nl + wr) / ((1.0 + wr) * (1.0 + wr)), vec3(0.0));
	if (LIGHT_IS_DIRECTIONAL) w = mix(w, vec3(0.5 + 0.5 * nl) / (1.0 + wr.g), portrait * wide);
	vec4 cone = v_f0 == 0.0 ? vec4(v_open.yz, sqrt(max(1.0 - dot(v_open.yz, v_open.yz), 0.0)), v_open.w) : v_open;
	float o = open_to(cone, to_rest * (INV_VIEW_MATRIX * vec4(sunward, 0.0)).xyz);
	float a = LIGHT_IS_DIRECTIONAL ? shade * (1.0 - side_dim * aside(INV_VIEW_MATRIX)) : ATTENUATION;
	if (LIGHT_IS_DIRECTIONAL) o = mix(o, 1.0, portrait * soft_key);      // 앞빛은 넓은 빛이라 턱 밑과 목이 까맣게 가리지 않는다
	o = mix(o, 1.0, v_ear);
	o = mix(o, mix(0.28, 1.0, o), v_hair);
	// 그늘의 가장자리도 붉은빛이 먼저 든다
	DIFFUSE_LIGHT += LIGHT_COLOR / PI * w * pow(vec3(o), mix(mix(vec3(0.72, 1.0, 1.12), vec3(0.88), v_dip), vec3(1.0), v_hair)) * a * (LIGHT_IS_DIRECTIONAL ? mix(sun, vec3(1.0), v_hair) : vec3(1.0));
	vec3 H = normalize(VIEW + LIGHT);
	float n = max(nl, 0.0), nv = max(dot(NORMAL, VIEW), 1e-4), nh = clamp(dot(NORMAL, H), 0.0, 1.0), lh = clamp(dot(LIGHT, H), 0.0, 1.0);
	float ag = ROUGHNESS * ROUGHNESS;
	float d = nh * ag, k = ag / max(1.0 - nh * nh + d * d, 1e-7);
	float V = 0.5 / max(mix(2.0 * n * nv, n + nv, ag), 1e-5);
	float f = 1.0 - lh;
	float away = gloss_sun * (1.0 - v_hair) * smoothstep(0.4, 0.8, -dot(LIGHT, VIEW));
	SPECULAR_LIGHT += LIGHT_COLOR * (n * k * k / PI * V * (v_f0 + max(mix(gloss, 1.0, v_hair) - v_f0, 0.0) * f * f * f * f * f)) * SPECULAR_AMOUNT * a * o * (1.0 - away) * step(0.001, v_f0) * mix(1.0, hair_sheen, v_hair);
}
