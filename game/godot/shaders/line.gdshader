// 낚싯줄 (#62, Claude가 정한 결정). 줄은 화소보다 가늘다. 그대로 그리면 점선이 되어 깜박이므로, 화면에서 한 화소 남짓한 너비로 넓히고
// 넓힌 만큼 옅게 한다. 점의 자리는 fishing.gd가 프레임마다 넣는다. UV.x가 점의 번호, UV.y가 줄의 양옆(-1, 1)이다.
shader_type spatial;
render_mode skip_vertex_transform, cull_disabled, shadows_disabled, depth_draw_never, specular_disabled;
#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/under.gdshaderinc"
uniform vec3 pts[32];
uniform float radius = 0.0014;  // 줄의 반지름 (m)
uniform float fade = 1.0;
uniform vec3 color : source_color = vec3(0.50, 0.44, 0.34); // 볕에 바랜 삼실의 빛. 어두운 뱃전과 물 앞에서 보인다
uniform float murk = 0.30;     // 물속의 줄은 가늘어서 물고기보다 빨리 물빛에 묻힌다 (m)
varying float cover;
varying vec3 wpos;
varying vec3 to_eye;

void vertex() {
	int i = int(UV.x + 0.5);
	vec3 p = pts[i];
	vec3 d = pts[min(i + 1, 31)] - pts[max(i - 1, 0)];
	vec3 c = (VIEW_MATRIX * vec4(p, 1.0)).xyz;
	vec3 dv = mat3(VIEW_MATRIX) * d;
	vec3 s = cross(dv, c);
	s = length(s) > 1e-7 ? normalize(s) : vec3(1.0, 0.0, 0.0);
	float px = 2.0 * -c.z / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y); // 이 거리에서 화소 하나의 크기 (m)
	float half_w = max(radius, 0.62 * px) + 0.5 * px;
	cover = min(radius / (0.62 * px), 1.0);
	VERTEX = c + s * UV.y * half_w;
	NORMAL = normalize(-c);
	wpos = p;
	to_eye = CAMERA_POSITION_WORLD - p;
}

void fragment() {
	float d = max(under_water(wpos), 0.0);
	float under = smoothstep(0.0, 0.01, d);
	float fres = 0.02 + 0.98 * pow(1.0 - clamp(normalize(to_eye).y, 0.0, 1.0), 5.0);
	ALBEDO = color;
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	ALPHA = fade * max(cover, 0.30) * (1.0 - smoothstep(0.45, 1.0, abs(UV.y))) * mix(1.0, exp(-d / murk) * (1.0 - fres), under);
	DEPTH = d > 0.0 ? depth_of(on_water(wpos, CAMERA_POSITION_WORLD), VIEW_MATRIX, PROJECTION_MATRIX) : FRAGCOORD.z;
	if (review_mask > 0.5) ALPHA = 0.0;
}
