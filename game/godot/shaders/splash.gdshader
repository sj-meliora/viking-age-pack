// 빗방울이 물을 때려 튀는 물방울 (sea_weather.gd, Claude가 정한 결정). 조각 하나가 짧게 튀었다가 다른 자리에서 다시 튄다.
// 물의 면은 sea.gdshader와 같은 물결의 식으로 셈하므로, 솟은 물결 위에서도 물에 붙어 튄다.
// INSTANCE_CUSTOM: 조각마다의 무작위 값 넷.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled, world_vertex_coords;

const int WAVES = 12;
uniform vec4 wave[WAVES]; // 파수 x, z, 위상, 진폭
uniform float clock = 0.0;
uniform vec3 tint = vec3(0.5);
const float SIDE = 17.0; // 튀는 자리의 상자 (m)
varying float v_a;

vec2 hash2(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	q += dot(q, q.yzx + 33.33);
	return fract((q.xx + q.yz) * q.zy);
}

void vertex() {
	vec4 r = INSTANCE_CUSTOM;
	float t = clock / mix(0.20, 0.34, r.a) + r.b * 17.0;
	float n = floor(t), age = fract(t);
	vec3 cam = CAMERA_POSITION_WORLD;
	vec2 h = hash2(vec2(mod(n, 977.0) + r.r * 61.0, r.g * 1000.0 + r.r * 37.0));
	vec2 e = fract(h - cam.xz / SIDE + 0.5) - 0.5;
	vec2 x = cam.xz + e * SIDE;
	vec3 o = vec3(0.0);
	for (int i = 0; i < WAVES; i++) {
		vec2 k = wave[i].xy;
		float th = dot(k, x) + wave[i].z;
		o.y += wave[i].w * sin(th);
		o.xz += normalize(k) * (wave[i].w * cos(th));
	}
	vec3 p = vec3(x.x, 0.0, x.y) + o;
	float d = distance(p, cam);
	float px = d * 2.0 / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
	float up = 4.0 * age * (1.0 - age); // 튀어 올랐다가 떨어진다
	vec2 size = vec2(mix(0.004, 0.013, age), 0.006 + mix(0.018, 0.050, r.r) * up);
	float wide = max(size.x, px * 0.7);
	v_a = size.x / wide * (1.0 - age * age) * smoothstep(0.8, 1.8, d) * (1.0 - smoothstep(0.34, 0.5, max(abs(e.x), abs(e.y))));
	VERTEX = p + INV_VIEW_MATRIX[0].xyz * (UV.x - 0.5) * 2.0 * wide + vec3(0.0, (1.0 - UV.y) * size.y, 0.0);
}

void fragment() {
	vec2 q = vec2(UV.x * 2.0 - 1.0, UV.y);
	// 가운데가 빈 왕관 모양: 밑은 넓고 옅으며 끝이 갈라진다
	float a = (1.0 - q.x * q.x) * smoothstep(0.0, 0.35, q.y) * mix(0.55, 1.0, abs(q.x));
	ALBEDO = tint * 1.35;
	ALPHA = a * v_a * 0.75;
}
