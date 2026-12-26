// 숲의 나무(멀리서 쓰는 그림): pipeline/vegetation이 나무 모델을 옆에서 구운 그림(아틀라스)을, 카메라를 향해 서는 판에
// 붙인다. 판은 세로를 세운 채로 돌고(원통 빌보드), 구운 노멀 그림으로 해와 하늘의 빛을 받는다.
// MultiMesh의 INSTANCE_CUSTOM.r은 칸의 번호다. 칸마다의 자리(cell_uv)와 크기, 밑동의 자리(cell_geo)는 world.gd가 넣는다.
// (Claude가 정한 결정, game/README.md)
shader_type spatial;
render_mode world_vertex_coords, cull_disabled, diffuse_lambert_wrap, specular_disabled, depth_prepass_alpha;

uniform sampler2D color_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform vec4 cell_uv[24];  // x0, y0, x1, y1 (0~1, 위가 0)
uniform vec4 cell_geo[24]; // 폭(m), 높이(m), 밑동의 x(0~1), 밑동의 y(0~1, 위가 0)
uniform sampler2D bare_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable; // 겨울의 자작나무 (#33)
uniform vec4 bare_rect = vec4(0.0, 0.0, 1.0, 1.0); // 아틀라스에서 이 그림이 차지하는 띠 (x0, y0, x1, y1)
uniform float tone = 1.0;
uniform float tone_far = 1.0; // 먼 나무의 tone. 밤에만 가까운 나무와 다르다: 뒤의 절벽을 밝힌 만큼 함께 밝힌다 (#41)
uniform vec4 moon_front = vec4(0.0); // xyz: 달이 있는 쪽, w: 달을 등지고 볼 때 갓을 더 밝히는 정도 (낮에는 0, #41)
uniform float cloud_shadow_k = 0.5; // 땅(terrain.gdshader)과 같은 구름의 그늘
uniform float stand = 1.0;    // 1이면 종과 크기를 숲의 무리로 묶은 값(world.gd의 _forest_stands)을 쓴다
uniform float far_flat = 0.5; // 멀리서 갓 하나하나의 굴곡을 덜고, 숲 지붕 하나로 빛을 받는 정도
uniform float far_even = 0.3; // 멀리서 종마다의 색을 숲의 색으로 모으는 정도
uniform float far_sink = 0.26; // 멀리서 소나무와 자작나무의 맨 줄기를 땅속으로 묻는 정도(나무 높이의 비율)
uniform vec3 canopy : source_color = vec3(0.22, 0.27, 0.17);
uniform float unlike = 1.0;    // 나무마다 그림을 달리하는 정도 (시험용: --fparam=unlike:0,near_lift:0이면 전의 숲)
uniform float near_lift = 0.6; // 가까운 갓의 노멀을 하늘 쪽으로 세우는 정도 (leaves.gdshader의 lift와 같게)
uniform vec3 spruce_near = vec3(1.9, 1.85, 1.25); // 가까운 가문비나무의 빛깔 (leaves.gdshader의 tint와 같게)
uniform vec3 spruce_far = vec3(1.7, 1.75, 1.25); // 먼 가문비나무의 빛깔. 구운 바늘잎은 거의 검어서, 그대로 두면 흐린 날에 하늘빛의 반사만 남아 잿빛 판이 된다
uniform float spec_far = 0.08; // 먼 나무가 하늘빛을 비추는 정도
uniform float crown_k = 0.45;  // 먼 갓의 위아래 명암: 꼭대기는 하늘을 받아 밝고 밑은 이웃한 갓에 가려 어둡다
uniform vec3 trunk_far : source_color = vec3(0.09, 0.08, 0.06); // 멀리서 본 숲 속의 줄기(갓 사이의 그늘에 묻힌다)

// 3D를 낮은 해상도로 그려 FSR로 키울 때 엔진이 낮추는 밉맵의 치우침(-log2(1/비율))을 되돌린다 (main.gd가 넣는다)
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/haze.gdshaderinc"
#include "res://shaders/mountain_shade.gdshaderinc"
#include "res://shaders/snow.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
global uniform float fsr_bias;

#include "res://shaders/cloud_shadow.gdshaderinc"

varying vec2 v_uv;
varying float v_shade;
varying float v_far;
varying float v_cloud;
varying float v_haze;
varying float v_lit; // 산의 그늘 밖이면 1 (#39)
varying vec3 v_hcol;
varying vec3 v_tint;
varying float v_up;
varying float v_birch; // 1이면 자작나무 (12번 칸부터)
varying float v_front; // 달빛을 정면으로 받는 갓의 밝기 (#41)
varying float v_shrub; // 1이면 집 쪽 벽의 바위틈에 붙은 덤불 (world.gd의 _wall_shrubs, #30)

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float s = length(MODEL_MATRIX[1].xyz);
	int ci = int(mix(INSTANCE_CUSTOM.r, INSTANCE_CUSTOM.b, stand) * 255.0 + 0.5);
	s *= mix(1.0, INSTANCE_CUSTOM.a * 2.0, stand);
	vec4 uvr = cell_uv[ci];
	vec4 g = cell_geo[ci];
	vec3 to_cam = CAMERA_POSITION_WORLD - root;
	to_cam.y = 0.0;
	to_cam = normalize(to_cam + vec3(1e-4, 0.0, 0.0));
	vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), to_cam));
	// 메시의 UV(0~1)를 칸 안의 자리로 옮기고, 밑동이 뿌리에 오도록 판을 놓는다
	vec2 q = UV; // x 오른쪽, y 아래
	// 종마다 그림이 여섯 장뿐이라 이웃한 나무가 같은 그림이면 되풀이로 보였다. 나무마다 좌우를 뒤집고, 폭과 기울기를 조금씩 달리한다 (#28)
	vec3 rh = fract(sin(dot(root.xz, vec2(12.9898, 78.233)) + vec3(0.0, 1.7, 3.1)) * 43758.5453) * unlike;
	bool flip = rh.x > 0.5;
	float x = (q.x - (flip ? 1.0 - g.z : g.z)) * g.x * s * length(MODEL_MATRIX[0].xyz) / length(MODEL_MATRIX[1].xyz); // 어린 나무는 폭만 넓힌다 (world.gd)
	x *= 1.0 + 0.24 * (rh.y - 0.5 * unlike);
	x += (g.w - q.y) * g.y * s * 0.10 * (rh.z - 0.5 * unlike);
	float y = (g.w - q.y) * g.y * s;
	float d = distance(CAMERA_POSITION_WORLD, root);
	v_far = smoothstep(90.0, 420.0, d);
	// 숲 속에서는 이웃한 나무에 가려 줄기가 보이지 않는다. 성긴 비탈의 소나무와 자작나무는 가는 줄기 위에 갓만 얹혀 야자수처럼
	// 보여서, 멀리서는 줄기를 땅속으로 내려 묻는다. 가문비나무(6~11번 칸)는 가지가 밑동까지 있어서 그대로 둔다
	float bare = (ci >= 6 && ci < 12) ? 0.0 : 1.0;
	y -= g.y * s * far_sink * bare * v_far * stand;
	// 덤불은 줄기를 바위틈에 묻고, 갓만 바위에 붙인다. 줄기까지 그리면 벽에 박힌 점처럼 떠 보였다
	v_shrub = step(1.5, INSTANCE_CUSTOM.g);
	y -= g.y * s * v_shrub * max(0.34 - far_sink * bare * v_far * stand, 0.0);
	VERTEX = root + right * x + vec3(0.0, y, 0.0);
	NORMAL = normalize(mix(to_cam, vec3(0.0, 1.0, 0.0), far_flat * v_far * 0.6));
	TANGENT = flip ? -right : right;
	BINORMAL = vec3(0.0, 1.0, 0.0);
	v_uv = mix(uvr.xy, uvr.zw, vec2(flip ? 1.0 - q.x : q.x, q.y));
	v_tint = (ci >= 6 && ci < 12) ? mix(spruce_near, spruce_far, v_far) : vec3(1.0);
	v_up = 1.0 - q.y;
	v_birch = ci >= 12 ? 1.0 : 0.0;
	v_front = 1.0 + moon_front.w * smoothstep(-0.1, 0.8, dot(normalize(CAMERA_POSITION_WORLD - root), moon_front.xyz));
	v_shade = INSTANCE_CUSTOM.g - 2.0 * v_shrub;
	v_haze = haze_amount(root + vec3(0.0, g.y * s * 0.5, 0.0), CAMERA_POSITION_WORLD);
	v_lit = mix(1.0, mtn_lit(root + vec3(0.0, g.y * s * 0.5, 0.0)), smoothstep(90.0, 220.0, d));
	v_hcol = haze_rgb(root, CAMERA_POSITION_WORLD, v_lit);
	v_cloud = cloud_shadow(root + vec3(0.0, g.y * s * 0.5, 0.0)) * smoothstep(90.0, 220.0, d) * cloud_shadow_k;
}

void fragment() {
	// 엔진이 고르는 밉맵을 그대로 읽는다(FSR로 키울 때 선명해진 몫만 되돌린다). 한 단계 더 흐린 밉맵을 읽으면 먼 갓이
	// 흐리고 둥근 솜뭉치로 부풀었다(#28)
	float bias = fsr_bias;
	bool bare = v_birch * snow_amount > 0.5;
	vec4 c = bare ? texture(bare_tex, (v_uv - bare_rect.xy) / (bare_rect.zw - bare_rect.xy), bias) : texture(color_tex, v_uv, bias);
	// 자르는 문턱은 거리와 상관없이 0.5다. 멀리서 낮추면 작은 밉맵의 묽은 알파까지 갓이 되어 갓이 크게 부풀었다(#28).
	// 갓의 가장자리는 화소 하나의 폭으로 부드럽게 섞는다: 칼같이 자르면 카메라가 움직일 때 잘리는 화소가 프레임마다
	// 바뀌어 숲이 깜박인다. 다 덮은 곳만 깊이를 미리 쓰고(depth_prepass_alpha), 가장자리는 섞어 그린다.
	float cut = 0.5;
	float aa = clamp((c.a - cut) / max(fwidth(c.a), 1e-3) + 0.5, 0.0, 1.0);
	if (bare) aa = clamp(c.a * 1.35 - 0.04, 0.0, 1.0); // 성긴 잔가지는 자르지 않고 옅은 만큼 비쳐 보이게 섞는다
	if (aa < 0.01) discard;
	ALPHA = aa;
	if (review_mask > 0.5) { if (aa < 0.5) discard; ALPHA = 1.0; }
	vec3 col = c.rgb * v_tint;
	// 멀리서 보면 숲 속의 줄기는 이웃한 갓에 가려 그늘에 묻힌다: 소나무의 주황 줄기가 점으로 보이지 않게 한다
	// 자작나무의 흰 줄기(밝고 빛깔이 옅음)도 함께 묻는다
	float sat = max(col.r, max(col.g, col.b)) - min(col.r, min(col.g, col.b));
	float lum0 = dot(col, vec3(0.3, 0.55, 0.15));
	float pale = smoothstep(0.10, 0.04, sat) * smoothstep(0.22, 0.40, lum0);
	float leafy = max(v_birch, v_shrub) * (1.0 - smoothstep(0.10, 0.04, sat) * smoothstep(0.22, 0.40, lum0)); // 흰 줄기는 물들지 않는다
	if (!bare) col = mix(col, season_birch(col, fract(v_shade * 7.31)), leafy);
	float trunk = bare ? 0.0 : max(smoothstep(0.015, 0.09, col.r - col.g) * (1.0 - leafy * autumn_amount), pale) * v_far;
	col = mix(col, trunk_far, trunk);
	// 멀어질수록 잎의 빛이 공기에 흐려진다: 채도를 덜고 조금 어둡게 해서, 갓이 하나하나 밝은 점으로 튀지 않게 한다
	float lum = dot(col, vec3(0.3, 0.55, 0.15));
	col = mix(col, vec3(lum), 0.25 * v_far) * mix(1.0, 0.82, v_far);
	col = mix(col, canopy * mix(0.75, 1.25, clamp(lum * 6.0, 0.0, 1.0)), far_even * v_far * (1.0 - leafy * max(autumn_amount, spring_amount * 0.5)));
	col *= mix(1.0, mix(1.0 - crown_k, 1.0 + crown_k, smoothstep(0.05, 0.95, v_up)), v_far);
	col *= mix(vec3(1.0), vec3(1.55, 1.45, 1.05), v_shrub); // 볕을 받는 자작나무 덤불은 숲의 갓보다 밝다
	if (snow_amount > 0.001) {
		// 겨울: 침엽수의 갓 윗면에 눈이 얹힌다. 잎이 진 자작나무는 겨울 그림의 색을 그대로 쓴다 (#33)
		float up2 = texture(normal_tex, v_uv, bias).g;
		float cap = smoothstep(0.66, 0.90, up2 + (v_up - 0.5) * 0.20 + (v_shade - 0.5) * 0.16) * mix(0.72, 0.50, v_far);
		col = bare ? c.rgb * mix(1.0, 0.85, v_far) : mix(col, SNOW_COL * mix(0.90, 0.66, v_far), cap * snow_amount);
	}
	ALBEDO = col * mix(tone, tone_far, v_far) * v_front * mix(0.85, 1.08, v_shade) * (1.0 - v_cloud);
	NORMAL_MAP = mix(texture(normal_tex, v_uv, bias).rgb, vec3(0.5, 0.5, 1.0), far_flat * v_far);
	// 갓의 아래쪽 뭉치는 땅을 보고 있어서 거의 검게 칠해졌다. 가까운 나무(leaves.gdshader의 lift)처럼 잎의 면을 하늘 쪽으로 세운다 (#28)
	vec3 nl3 = NORMAL_MAP * 2.0 - 1.0;
	nl3.z = sqrt(max(0.0, 1.0 - dot(nl3.xy, nl3.xy)));
	nl3 = normalize(nl3 + vec3(0.0, near_lift * (1.0 - v_far), 0.0));
	NORMAL_MAP = nl3 * 0.5 + 0.5;
	ROUGHNESS = 0.9;
	// 기본값(0.5)이면 하늘빛의 반사가 얹혀서, 가까이 선 짙은 가문비나무가 잿빛 종이처럼 떠 보였다. 멀리서도 낮춘다:
	// 0.5로 두었더니 흐린 날의 먼 가문비나무가 벽보다 밝은 잿빛 판으로 떴다 (#28)
	SPECULAR = mix(0.04, spec_far, v_far);
	BACKLIGHT = col * 0.25 * (1.0 - v_cloud) * (1.0 - v_haze);
	ALBEDO *= 1.0 - v_haze;
	EMISSION = v_hcol * v_haze;
	if (far_sun.r > 0.0005) {
		vec3 fsn = NORMAL_MAP * 2.0 - 1.0;
		fsn.z = sqrt(max(0.0, 1.0 - dot(fsn.xy, fsn.xy)));
		float nl = dot(normalize(TANGENT * fsn.x + BINORMAL * fsn.y + NORMAL * fsn.z), (VIEW_MATRIX * vec4(sky_sun, 0.0)).xyz);
		EMISSION += ALBEDO * far_sun.rgb * max(nl + 0.9, 0.0) / 3.61 * v_lit * v_far; // 가까운 나무는 땅처럼 엔진의 빛만 받는다
	}
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_FOREST); }
}

// 엔진의 셈(diffuse_lambert_wrap과 뒤에서 비치는 빛)을 그대로 옮기고, 직사광에만 산의 그늘을 곱한다 (#39)
void light() {
	float r1 = 1.0 + ROUGHNESS;
	float d = max((dot(NORMAL, LIGHT) + ROUGHNESS) / (r1 * r1), 0.0) / PI;
	float at = ATTENUATION * (LIGHT_IS_DIRECTIONAL ? v_lit : 1.0);
	DIFFUSE_LIGHT += LIGHT_COLOR * (d + (1.0 / PI - d) * BACKLIGHT) * at;
}
