// 내리는 비와 눈보라 (sea_weather.gd, Claude가 정한 결정): 카메라를 둘러싼 상자에 흩어 둔 조각을 바람에 실어 옮기고, 상자의 끝을 넘은
// 것은 반대쪽에서 다시 나타나게 한다(snowfall.gdshader와 같은 방법). 조각은 눈에 보이는 짧은 시간 동안 지나간 만큼 길게 늘인다.
// 길이와 기울기는 카메라에서 본 빠르기를 따르므로, 배가 빨리 달리면 빗줄기가 앞에서 날아든다.
// INSTANCE_CUSTOM: rgb는 상자 안의 자리(0~1), a는 조각마다의 무작위 값.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled, world_vertex_coords;

uniform vec3 box = vec3(20.0, 11.0, 20.0);
uniform vec3 drift[4]; // 네 무리가 옮겨 간 거리. 상자의 크기로 접어 둔 값이라 오래 켜 두어도 떨리지 않는다
uniform vec3 way[4];   // 카메라에서 본 빠르기 (m/s)
uniform float icy = 0.0;
uniform float far = 0.0; // 1이면 멀리 겹쳐 보이는 줄기
uniform vec3 tint = vec3(0.5);
varying float v_a;
varying float v_round; // 1이면 눈송이처럼 둥글다

void vertex() {
	int c = INSTANCE_ID & 3;
	float r = INSTANCE_CUSTOM.a;
	vec3 cam = CAMERA_POSITION_WORLD;
	vec3 q = INSTANCE_CUSTOM.rgb * box + drift[c];
	q += icy * vec3(sin(TIME * (1.3 + r) + r * 40.0), 0.6 * sin(TIME * (1.7 + r) + r * 71.0), cos(TIME * (1.1 + r * 0.8) + r * 23.0)) * 0.16; // 눈송이는 흔들리며 난다
	vec3 e = fract((q - cam) / box + 0.5) - 0.5;
	vec3 p = cam + e * box;
	float d = distance(p, cam);
	float px = d * 2.0 / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y); // 화소 하나의 크기 (m)
	float shut = mix(mix(0.022, 0.014, icy), mix(0.060, 0.034, icy), far);
	vec3 a = way[c] * shut;
	float wide = mix(mix(0.0016, 0.0070, icy) * mix(0.8, 1.7, fract(r * 7.7)), mix(0.013, 0.026, icy), far);
	float len = max(length(a), wide * 2.0);
	vec3 ax = length(a) > 1e-4 ? normalize(a) : vec3(0.0, -1.0, 0.0);
	vec3 sd = cross(ax, p - cam);
	sd = length(sd) > 1e-4 ? normalize(sd) : INV_VIEW_MATRIX[0].xyz;
	// 화소보다 가늘어지지 않게 하되 그만큼 옅게 한다
	float w2 = max(wide, px * 0.75);
	vec3 m = abs(e) * 2.0;
	v_a = (wide / w2) * smoothstep(0.5, 1.6, d) * (1.0 - smoothstep(0.72, 1.0, max(m.x, m.z))) * (1.0 - smoothstep(0.8, 1.0, m.y));
	if (far > 0.5) v_a *= smoothstep(8.0, 18.0, d);
	v_round = smoothstep(6.0, 2.0, len / wide);
	VERTEX = p + ax * (UV.y - 0.5) * len + sd * (UV.x - 0.5) * 2.0 * w2;
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float line = (1.0 - q.x * q.x) * (1.0 - q.y * q.y);
	float dot_ = 1.0 - smoothstep(0.45, 1.0, length(q));
	ALBEDO = tint * mix(1.18, 1.35, icy);
	ALPHA = mix(line, dot_, v_round * icy) * v_a * mix(mix(0.80, 0.95, icy), mix(0.36, 0.50, icy), far);
}
