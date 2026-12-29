// 돛대와 돛의 줄 (#79, Claude가 정한 결정). 줄은 6 m만 떨어져도 두 화소보다 가늘다. 낚싯줄(line.gdshader)처럼 화면에서 너비를 지키고,
// 넓힌 만큼 옅게 해서 점선이 되지 않게 한다. 화소마다 덮인 몫은 줄의 폭과 화소의 폭으로 바로 셈한다. 그래야 줄이 화소의 어디에 걸려도
// 합이 같아서, 기운 줄이 굵은 마디와 가는 마디로 갈라져 사슬처럼 보이지 않는다. 두 끝의 자리는 sailing.gd가 배의 좌표로 넣는다. 굵기가 0이면 그리지 않는다.
shader_type spatial;
render_mode skip_vertex_transform, cull_disabled, shadows_disabled, depth_draw_never;
#include "res://shaders/review_mask.gdshaderinc"
uniform vec4 ends[32];
uniform vec3 color : source_color = vec3(0.40, 0.345, 0.265); // 바랜 삼밧줄
varying float cover;
varying float gone;
varying float turns;
varying vec2 wide; // 줄의 반폭과 띠의 반폭 (화소)

void vertex() {
	int i = int(UV2.x + 0.5);
	vec4 a = ends[i * 2];
	vec4 b = ends[i * 2 + 1];
	float s = UV.x;
	vec3 p = mix(a.xyz, b.xyz, s) - vec3(0.0, a.w * 4.0 * s * (1.0 - s), 0.0);
	vec3 d = b.xyz - a.xyz - vec3(0.0, a.w * 4.0 * (1.0 - 2.0 * s), 0.0);
	vec3 c = (MODELVIEW_MATRIX * vec4(p, 1.0)).xyz;
	vec3 dv = mat3(MODELVIEW_MATRIX) * d;
	vec3 side = cross(dv, c);
	side = length(side) > 1e-7 ? normalize(side) : vec3(1.0, 0.0, 0.0);
	float px = 2.0 * -c.z / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
	float r = b.w;
	float half_w = max(r, 0.62 * px) + 0.5 * px;
	cover = min(r / (0.62 * px), 1.0);
	wide = vec2(half_w / px - 0.5, half_w / px);
	gone = step(r, 0.0);
	turns = s * length(d) / 0.035;
	VERTEX = gone > 0.5 ? vec3(0.0, 0.0, 10.0) : c + side * UV.y * half_w;
	NORMAL = normalize(cross(side, dv) * sign(dot(cross(side, dv), -c)) + side * UV.y * 0.8);
}

void fragment() {
	if (gone > 0.5) discard;
	float twist = 0.5 + 0.5 * sin((turns + UV.y * 0.35) * 6.2832);
	ALBEDO = color * mix(1.0, 0.86 + 0.20 * twist, 1.0 - smoothstep(0.25, 0.6, fwidth(turns)));
	ROUGHNESS = 0.95;
	SPECULAR = 0.1;
	ALPHA = max(cover, 0.35) * clamp(wide.x + 0.5 - abs(UV.y) * wide.y, 0.0, 1.0);
	if (review_mask > 0.5) ALPHA = 0.0;
}
