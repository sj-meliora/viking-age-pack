// 바위: 빙하에 닦인 잿빛 편마암. 세 방향에서 비춘 노이즈로 얼룩과 결, 갈라진 틈, 벽면을 타고 흐른 물의 검은 줄을 만들고,
// 위를 보는 면에는 어두운 이끼가 조금, 지의류는 작은 점으로 앉는다. (#30)
// 바위의 메시에는 접선이 없어서 NORMAL_MAP 대신, 세 방향으로 읽은 굴곡을 세계 좌표의 법선으로 바로 준다.
// (처음에는 연두색 이끼가 꼭대기를 덮어서 바위마다 이끼 모자를 쓴 것처럼 보였다.) (Claude가 정한 결정)
shader_type spatial;
render_mode diffuse_burley;
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/rock_joints.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"

uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 stone_a : source_color = vec3(0.52, 0.50, 0.46);
uniform vec3 stone_b : source_color = vec3(0.33, 0.32, 0.30);
uniform vec3 moss : source_color = vec3(0.17, 0.20, 0.09);
uniform vec3 lichen : source_color = vec3(0.64, 0.64, 0.58);
uniform vec3 lichen_o : source_color = vec3(0.60, 0.44, 0.20);
global uniform float rock_fill; // 그늘진 바위가 볕 든 풀밭과 자갈에서 되받는 빛 (world.gd의 MOODS)
uniform float moss_amount = 1.0;
uniform float bump = 0.9;
uniform float snow_k = 1.0; // 눈이 얹히는 정도: 사람이 밟는 디딤돌은 적다 (#33)
uniform bool merged = false; // 여러 바위를 한 메시로 합친 것: 바위 안의 높이를 꼭짓점 색의 R에서 읽는다 (world.gd의 _merge_rocks)

varying vec3 wpos;
varying vec3 wnorm;
varying vec3 lpos;

vec3 tri_w(vec3 n) {
	vec3 b = pow(abs(n), vec3(4.0));
	return b / (b.x + b.y + b.z);
}

float tri(sampler2D t, vec3 p, vec3 b, float s) {
	return texture(t, p.zy * s).r * b.x + texture(t, p.xz * s).r * b.y + texture(t, p.xy * s).r * b.z;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	// 물에 비친 그림을 그리는 카메라는 물 밑에 있다. 바위의 물에 잠긴 부분이 그 앞을 가리지 않게 물의 높이로 눌러 편다 (#29)
	if (CAMERA_POSITION_WORLD.y < 0.0 && wpos.y < 0.0) {
		wpos.y = 0.0;
		VERTEX = (inverse(MODEL_MATRIX) * vec4(wpos, 1.0)).xyz;
	}
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	lpos = merged ? vec3(VERTEX.x, COLOR.r * 2.0 - 1.0, VERTEX.z) : VERTEX;
}

void fragment() {
	vec3 N = normalize(wnorm);
	vec3 b = tri_w(N);
	float n1 = tri(noise_a, wpos, b, 0.18);
	float n2 = tri(noise_b, wpos, b, 0.9);
	float n3 = tri(noise_b, wpos, b, 3.7);
	vec3 col = mix(stone_b, stone_a, smoothstep(0.25, 0.8, n1 * 0.7 + n2 * 0.4));
	col *= mix(1.0, 0.84 + 0.32 * n3, mix(1.0, 0.45, joint_on));
	// 큰 얼룩: 이끼가 얇게 앉은 초록과 녹물의 갈색. 땅의 바위(terrain.gdshader)와 같은 값이다 (#30)
	float a1 = tri(noise_a, wpos + 7.3, b, 0.11);
	float a2 = tri(noise_b, wpos + 3.1, b, 0.29);
	col = mix(col, col * vec3(0.80, 0.90, 0.62), smoothstep(0.48, 0.70, a1 * 0.6 + a2 * 0.5) * 0.7);
	col = mix(col, col * vec3(1.12, 0.94, 0.74), smoothstep(0.52, 0.72, (1.0 - a1) * 0.6 + a2 * 0.5) * 0.5);
	// 편마암의 결: 비스듬한 층이 밝고 어둡게 번갈아 든다
	float band = sin(dot(wpos, vec3(0.35, 1.0, 0.2)) * 3.1 + n2 * 7.0);
	col *= 1.0 + 0.07 * band;
	// 갈라진 틈: 노이즈의 등고선 가는 줄
	float c1 = tri(noise_b, wpos, b, 0.33);
	float c2 = tri(noise_b, wpos, b, 0.81);
	float crack = max(1.0 - smoothstep(0.0, 0.028, abs(c1 - 0.5)), (1.0 - smoothstep(0.0, 0.02, abs(c2 - 0.5))) * 0.6);
	col *= 1.0 - 0.55 * crack;
	// 판과 틈: 옆을 보는 면에서 세고, 꼭대기에서는 옅다
	vec2 jb = vec2(0.47, 0.0);
	float jw = joint_on * (1.0 - smoothstep(0.72, 0.95, abs(N.y)) * 0.75);
	vec3 jd = rock_joints(wpos, N, jb);
	col *= mix(1.0, clamp(1.0 + (jb.x - 0.47) * 3.6, 0.3, 1.25), jw);
	// 벽면을 타고 흐른 물의 검은 줄: 옆을 보는 면에서 위아래로 늘인 노이즈
	float side = 1.0 - smoothstep(0.55, 0.85, abs(N.y));
	float bs = b.x + b.z + 1e-4;
	float st = (texture(noise_b, vec2(wpos.z * 1.1, wpos.y * 0.09)).r * b.x + texture(noise_b, vec2(wpos.x * 1.1, wpos.y * 0.09)).r * b.z) / bs;
	col *= 1.0 - 0.32 * smoothstep(0.56, 0.74, st) * side;
	// 이끼: 비가 고이는 평평한 꼭대기에만 어두운 얼룩으로
	float up = N.y;
	float m = smoothstep(0.82, 0.96, up + (n2 - 0.5) * 0.3) * smoothstep(0.52, 0.72, n1 + n3 * 0.3) * moss_amount;
	col = mix(col, moss * (0.75 + 0.5 * n3), m * 0.85);
	// 틈과 턱에 고인 흙에서 풀과 이끼가 난다
	col = mix(col, moss * (1.3 + 0.9 * n2), clamp(jb.y * 1.7, 0.0, 1.0) * smoothstep(0.3, 0.6, n1) * 0.75 * jw);
	// 지의류: 잿빛 점이 무리 지어 앉고, 드물게 주황빛 점이 있다
	float ls = tri(noise_b, wpos, b, 7.3);
	float l = smoothstep(0.64, 0.72, ls) * smoothstep(0.35, 0.65, n2) * (1.0 - m);
	col = mix(col, lichen * (0.85 + 0.3 * n3), l * 0.6);
	float lo = smoothstep(0.7, 0.76, tri(noise_b, wpos, b, 5.1)) * smoothstep(0.62, 0.8, n1) * (1.0 - m) * smoothstep(-0.2, 0.6, up);
	col = mix(col, lichen_o, lo * 0.5);
	// 땅에 닿는 아래쪽은 흙이 묻어 어둡다. 물가의 바위는 물에 젖어 어둡다.
	col *= mix(0.62, 1.0, smoothstep(-0.18, 0.12, lpos.y));
	float wet = 1.0 - smoothstep(0.05, 0.4, wpos.y);
	col *= mix(1.0, 0.6, wet);
	// 겨울: 위를 보는 면과 턱에 눈이 얹힌다 (#33)
	float snw = 0.0;
	if (snow_amount > 0.001) {
		snw = snow_on(N.y, n1 * 0.4 + n2 * 0.6, 0.42, 0.66) * smoothstep(0.30, 0.55, wpos.y) * snow_k;
		col = mix(col, SNOW_COL * (0.92 + 0.12 * n1), snw);
	}
	ALBEDO = col;
	ROUGHNESS = mix(mix(mix(0.84, 0.95, m), 0.55, wet), SNOW_ROUGH, snw);
	SPECULAR = 0.3; // 적지 않으면 0.5라서 비껴 본 면이 하늘빛을 얹고 허옇게 뜬다
	// 굴곡: 세 방향에서 읽은 잔 굴곡(0.7/m)과 큰 굴곡(0.23/m)을 표면의 법선에 더한다 (whiteout 섞기)
	vec3 tx = (texture(detail_normal, wpos.zy * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.zy * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
	vec3 ty = (texture(detail_normal, wpos.xz * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.xz * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
	vec3 tz = (texture(detail_normal, wpos.xy * 0.7).rgb * 2.0 - 1.0) + (texture(detail_normal, wpos.xy * 0.23 + 0.31).rgb * 2.0 - 1.0) * 0.8;
	float bk = bump * mix(1.0, 0.55, joint_on); // 잔 굴곡이 세면 어디나 같은 알갱이로 보인다
	tx = vec3(tx.xy * bk + N.zy, N.x);
	ty = vec3(ty.xy * bk + N.xz, N.y);
	tz = vec3(tz.xy * bk + N.xy, N.z);
	vec3 wn = normalize(tx.zyx * b.x + ty.xzy * b.y + tz.xyz * b.z);
	wn = normalize(wn - (jd - wn * dot(jd, wn)) * jw * joint_nk);
	wn = normalize(mix(wn, N, snw * 0.8));
	NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	EMISSION = col * vec3(1.0, 0.92, 0.74) * rock_fill * (1.0 - 0.6 * clamp(N.y, 0.0, 1.0));
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_ROCKS); }
}
