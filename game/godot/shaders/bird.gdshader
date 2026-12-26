// 피요르드 위를 도는 갈매기와 까마귀 (#32, Claude가 정한 결정). 그리기 호출은 하나이고, 나는 길과 날갯짓을 셰이더가 정한다.
// 인스턴스의 자리는 맴도는 원의 가운데이고, 기저의 크기가 새의 크기다.
// INSTANCE_CUSTOM: r 원의 반지름(m), g 무작위 위상(0~1), b 빠르기(m/s, 부호는 도는 쪽), a 0 갈매기 / 1 까마귀.
// 메시(world.gd의 _bird_mesh)는 +z가 앞, +y가 위다. UV.x 날개의 폭 방향 자리(어깨 0, 끝 1), UV.y 0 몸, 0.5 꼬리, 1 날개.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, shadows_disabled;

#include "res://shaders/review_mask.gdshaderinc"
uniform float awake = 1.0; // 1 낮, 0 밤. 어스름에 멀어지듯 작아진다 (world.gd)
const float SHOULDER = 0.05;
const float ELBOW = 0.30;
varying vec3 v_col;
varying vec3 v_under;
varying float v_wing;

vec3 path(vec3 c, float R, float ph, float v, float t) {
	float a = ph * 6.2832 + v * t / R;
	vec2 drift = vec2(sin(t * 0.041 + ph * 17.0), cos(t * 0.031 + ph * 29.0)) * R * 0.45;
	float r2 = R * (1.0 + 0.16 * sin(a * 2.0 + ph * 9.0));
	return c + vec3(cos(a) * r2 + drift.x, 1.6 * sin(t * 0.23 + ph * 40.0) + 0.8 * sin(a * 2.0), sin(a) * r2 * 0.72 + drift.y);
}

void vertex() {
	float size = length(MODEL_MATRIX[0].xyz);
	vec3 c = MODEL_MATRIX[3].xyz;
	vec3 q = (inverse(MODEL_MATRIX) * vec4(VERTEX, 1.0)).xyz;
	vec3 nl = normalize(transpose(mat3(MODEL_MATRIX)) * NORMAL);
	float R = INSTANCE_CUSTOM.r;
	float ph = INSTANCE_CUSTOM.g;
	float v = INSTANCE_CUSTOM.b;
	float raven = step(0.5, INSTANCE_CUSTOM.a);
	float t = TIME;
	// 날갯짓: 몇 번 치고 한참 활공한다. 까마귀는 더 자주 친다
	float beat = smoothstep(mix(0.15, -0.35, raven), mix(0.55, 0.05, raven), sin(t * (0.55 + 0.2 * ph) + ph * 50.0));
	float w = t * mix(17.0, 21.0, fract(ph * 7.7)) + ph * 60.0;
	float a1 = mix(0.16, 0.10 + 0.50 * sin(w), beat);
	float a2 = mix(-0.30, 0.34 * sin(w - 1.1) - 0.10, beat);
	if (UV.y > 0.75) {
		float s = sign(q.x);
		float d = abs(q.x);
		vec2 el = vec2(SHOULDER, 0.02) + vec2(cos(a1), sin(a1)) * (ELBOW - SHOULDER);
		vec2 p2 = d <= ELBOW ? vec2(SHOULDER, 0.02) + vec2(cos(a1), sin(a1)) * (d - SHOULDER) : el + vec2(cos(a1 + a2), sin(a1 + a2)) * (d - ELBOW);
		float an = d <= ELBOW ? a1 : a1 + a2;
		q.xy = vec2(p2.x * s, p2.y + q.y);
		nl = normalize(vec3(-sin(an) * s, cos(an), 0.0));
	}
	q.y += -0.03 * sin(w) * beat; // 날개를 내릴 때 몸이 조금 들린다
	vec3 p0 = path(c, R, ph, v, t);
	vec3 p1 = path(c, R, ph, v, t + 0.12);
	vec3 p2 = path(c, R, ph, v, t + 0.24);
	vec3 f = normalize(p1 - p0);
	vec3 side = normalize(cross(vec3(0.0, 1.0, 0.0), f));
	float turn = dot(p2 - 2.0 * p1 + p0, side) / (0.12 * 0.12); // 도는 쪽으로의 가속도
	float bank = atan(turn / 9.8);
	vec3 up = normalize(cross(f, side) * cos(bank) + side * sin(bank));
	side = normalize(cross(up, f));
	float d = distance(p0, CAMERA_POSITION_WORLD);
	size *= awake * max(1.0, d * 0.007); // 멀면 화소보다 가늘어져 깜박이므로 조금 키운다
	VERTEX = p0 + (side * q.x + up * q.y + f * q.z) * size;
	NORMAL = normalize(side * nl.x + up * nl.y + f * nl.z);
	v_wing = step(0.75, UV.y);
	float tip = smoothstep(0.78, 0.86, UV.x) * v_wing;
	vec3 gull = mix(vec3(0.74, 0.74, 0.72), vec3(0.36, 0.39, 0.43), max(v_wing, smoothstep(0.02, 0.05, q.y) * (1.0 - step(0.25, UV.y)) * (1.0 - smoothstep(0.10, 0.16, q.z))));
	gull = mix(gull, vec3(0.03), tip);
	gull = mix(gull, vec3(0.62, 0.38, 0.06), step(0.235, q.z) * (1.0 - v_wing));
	v_col = mix(gull, vec3(0.022, 0.022, 0.026), raven);
	v_under = mix(mix(vec3(0.74, 0.74, 0.72), vec3(0.05), tip), vec3(0.022, 0.022, 0.026), raven);
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	vec3 up_v = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
	vec3 c = mix(v_col, dot(NORMAL, up_v) < 0.0 ? v_under : v_col, v_wing);
	ALBEDO = c;
	ROUGHNESS = 0.8;
	SPECULAR = 0.2;
	BACKLIGHT = c * 0.35 * v_wing; // 날개는 해를 조금 비친다
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); SPECULAR = 0.0; EMISSION = rm_color(RM_OTHER); }
}
