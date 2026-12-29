// 고기 떼 위를 도는 세가락갈매기 (#80, Claude가 정한 결정). 길은 flock.gdshaderinc가 정하고, 여기서는 날개와 몸의 방향을 정한다.
// 메시(world.gd의 _bird_mesh)는 +z가 앞, +y가 위다. UV.x 날개의 폭 방향 자리(어깨 0, 끝 1), UV.y 0 몸, 0.5 꼬리, 1 날개.
// 몸은 땅이 아니라 공기에 대해 나아가는 쪽을 본다. 바람을 거슬러 머물 때에도 바람 쪽을 보고 난다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, shadows_disabled;
#include "res://shaders/flock.gdshaderinc"
global uniform float snow_amount;
#include "res://shaders/review_mask.gdshaderinc"
const float SHOULDER = 0.05;
const float ELBOW = 0.30;
const float AIR = 4.0;      // 새가 느끼는 바람 (m/s)
varying vec3 v_col;
varying vec3 v_under;
varying float v_wing;

void vertex() {
	float size = length(MODEL_MATRIX[0].xyz);
	vec3 home = MODEL_MATRIX[3].xzy;
	vec3 q = (inverse(MODEL_MATRIX) * vec4(VERTEX, 1.0)).xyz;
	vec3 nl = normalize(transpose(mat3(MODEL_MATRIX)) * NORMAL);
	vec4 c = INSTANCE_CUSTOM;
	float sit = max(step(0.5, c.a), 1.0 - smoothstep(0.55 * c.r, 0.55 * c.r + 0.40, awake)); // 밤이 오면 하나씩 내려앉는다
	vec3 p0 = fly(home, c, now);
	vec3 pa = fly(home, c, now - 0.06);
	vec3 pb = fly(home, c, now + 0.06);
	float hit = since_hit(c, now);
	p0.xz = dodge(p0.xz);
	vec2 rest = dodge(home.xy + vec2(sin(c.r * 77.0), cos(c.r * 53.0)) * 6.0 + vec2(sin(now * 0.05 + c.r * 9.0), cos(now * 0.04 + c.r * 5.0)));
	float lift = p0.y < 9.0 || sit > 0.0 ? sea_y(mix(p0.xz, rest, sit)) : 0.0;
	p0.y += lift * (1.0 - smoothstep(4.0, 9.0, p0.y));
	vec3 vel = (pb - pa) / 0.12;
	vec3 air = vel - vec3(wind.x, 0.0, wind.y) * AIR;
	float fall = hit > -FALL && hit < 0.0 ? smoothstep(-FALL, -FALL * 0.45, hit) : 0.0;
	air.y *= mix(0.45, 1.0, fall); // 오르내릴 때 몸은 길보다 덜 기운다
	vec3 f = normalize(air + vec3(1e-4));
	f = normalize(mix(f, normalize(vec3(-wind.x, 0.0, -wind.y) + vec3(sin(c.r * 61.0), 0.0, cos(c.r * 43.0)) * 0.35), sit));

	// 날갯짓: 찾는 동안은 치다가 미끄러지고, 머물 때와 날아오를 때는 바쁘게 친다
	float work = hit > -FALL - 2.4 && hit < -FALL ? 1.0 : (hit > UNDER && hit < UNDER + 3.4 ? 1.0 : 0.0);
	float beat = max(work, smoothstep(-0.1, 0.4, sin(now * (0.7 + 0.25 * c.r) + c.r * 50.0)));
	float w = now * mix(19.0, 23.0, fract(c.r * 7.7)) + c.r * 60.0;
	float a1 = mix(0.16, 0.10 + 0.55 * sin(w), beat);
	float a2 = mix(-0.30, 0.36 * sin(w - 1.1) - 0.10, beat);
	a1 = mix(a1, 0.05, fall);
	a2 = mix(a2, 0.0, fall);
	if (UV.y > 0.75) {
		float s = sign(q.x);
		float d = abs(q.x);
		vec2 el = vec2(SHOULDER, 0.02) + vec2(cos(a1), sin(a1)) * (ELBOW - SHOULDER);
		vec2 p2 = d <= ELBOW ? vec2(SHOULDER, 0.02) + vec2(cos(a1), sin(a1)) * (d - SHOULDER) : el + vec2(cos(a1 + a2), sin(a1 + a2)) * (d - ELBOW);
		float an = d <= ELBOW ? a1 : a1 + a2;
		vec3 open = vec3(p2.x * s, p2.y + q.y, q.z);
		vec3 dart = vec3(s * (SHOULDER + (d - SHOULDER) * 0.42), 0.03, q.z - (d - SHOULDER) * 0.62); // 떨어질 때는 날개를 뒤로 접는다
		vec3 shut = vec3(s * (0.080 - 0.055 * UV.x), 0.030 + 0.034 * UV.x + q.z * 0.10, mix(0.10, -0.40, UV.x) + q.z * 0.45); // 앉으면 등에 포갠다
		q = mix(mix(open, dart, fall), shut, sit);
		nl = normalize(mix(vec3(-sin(an) * s, cos(an), 0.0), vec3(s * 0.7, 0.7, 0.0), sit));
	}
	float head = q.z; // 색은 목을 세우기 전의 자리로 정한다
	float neck = sit * smoothstep(0.09, 0.19, q.z) * (1.0 - step(0.75, UV.y)); // 앉으면 목을 세운다
	q.y += 0.115 * neck;
	q.z -= 0.075 * neck;
	q.y += -0.03 * sin(w) * beat * (1.0 - sit) * (1.0 - fall);
	vec3 side = normalize(cross(vec3(0.0, 1.0, 0.0), f) + vec3(1e-5));
	float turn = dot(pb - 2.0 * fly(home, c, now) + pa, side) / (0.06 * 0.06);
	float bank = clamp(atan(turn / 9.8), -1.0, 1.0) * (1.0 - sit) * (1.0 - fall);
	vec3 up = normalize(cross(f, side) * cos(bank) + side * sin(bank));
	side = normalize(cross(up, f));
	vec3 at = mix(p0, vec3(rest.x, lift + 0.02, rest.y), sit);
	float away = distance(at, CAMERA_POSITION_WORLD);
	size *= swell(away, mix(1.0, 0.25, sit)); // 물에 앉은 새까지 키우면 수평선에 흰 줄이 생긴다
	VERTEX = at + (side * q.x + up * q.y + f * q.z) * size;
	NORMAL = normalize(side * nl.x + up * nl.y + f * nl.z);
	v_wing = step(0.75, UV.y);
	float tip = smoothstep(0.80, 0.86, UV.x) * v_wing;
	float back = max(v_wing, smoothstep(-0.02, 0.012, q.y) * (1.0 - step(0.25, UV.y)) * (1.0 - smoothstep(0.08, 0.13, head)));
	// 원해의 볕과 노출에서는 실제 깃털의 밝기(0.7)가 모두 희게 날아가서 0.3으로 낮췄다
	vec3 col = mix(vec3(0.30, 0.30, 0.292), vec3(0.085, 0.096, 0.112), back);
	col = mix(col, vec3(0.012), tip);
	v_col = mix(col, vec3(0.30, 0.22, 0.03), step(0.235, head) * (1.0 - v_wing));
	v_under = mix(vec3(0.24, 0.25, 0.262), vec3(0.02), tip); // 밝은 하늘에 묻히지 않게 그늘진 쪽을 어둡게 둔다
	// 배에서 보면 먼 새는 밝은 하늘을 등진다. 흰 새는 하늘에 묻히므로 멀수록 그늘진 그림자의 빛깔로 바꾼다. 물에 앉은 새는 희게 둔다
	float far = smoothstep(90.0, 330.0, away) * (1.0 - sit) * smoothstep(0.004, 0.012, (at.y - CAMERA_POSITION_WORLD.y) / away);
	// 먼 새의 빛깔: 하늘 앞에서는 검은 새가, 어두운 산 앞에서는 볕을 받은 흰 새가 보인다. 그래서 떼를 둘로 나눈다. 눈 덮인 산 앞에서는 거의 모두 검게 둔다
	vec3 seen = fract(INSTANCE_CUSTOM.r * 37.7) < mix(0.45, 0.10, snow_amount) ? vec3(0.40) : vec3(0.022, 0.025, 0.031);
	v_col = mix(v_col, seen, far * 0.9);
	v_under = mix(v_under, seen, far * 0.9);
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	vec3 up_v = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
	vec3 c = mix(v_col, dot(NORMAL, up_v) < 0.0 ? v_under : v_col, v_wing);
	ALBEDO = c;
	ROUGHNESS = 0.8;
	SPECULAR = 0.2;
	BACKLIGHT = c * 0.10 * v_wing;
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); SPECULAR = 0.0; EMISSION = rm_color(RM_OTHER); }
}
