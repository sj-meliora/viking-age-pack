// 내리는 눈 (#33, Claude가 정한 결정): 카메라를 둘러싼 상자(한 변 box m)에 눈송이를 흩어 두고, 상자의 끝을 넘은 것은 반대쪽에서
// 다시 나타나게 한다. 눈송이의 자리는 세계에 붙어 있어서, 걸으면 눈 사이를 지나간다. 그리기 호출은 하나다.
// INSTANCE_CUSTOM: rgb는 상자 안의 자리(0~1), a는 송이마다의 무작위 값.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled, world_vertex_coords;

uniform vec3 box = vec3(24.0, 12.0, 24.0);
uniform vec3 fall = vec3(0.45, -0.95, 0.18); // 바람에 비껴 내리는 빠르기 (m/s)
uniform vec3 flake_col = vec3(0.62, 0.66, 0.72); // 날씨마다 world.gd가 넣는다
varying float v_a;

void vertex() {
	float r = INSTANCE_CUSTOM.a;
	vec3 cam = CAMERA_POSITION_WORLD;
	vec3 q = INSTANCE_CUSTOM.rgb * box + fall * TIME * (0.75 + 0.5 * r);
	q.xz += vec2(sin(TIME * (0.7 + r) + r * 40.0), cos(TIME * (0.6 + r * 0.8) + r * 23.0)) * 0.22;
	vec3 p = cam + (fract((q - cam) / box + 0.5) - 0.5) * box;
	float d = distance(p, cam);
	float s = mix(0.007, 0.017, fract(r * 7.7));
	// 멀리서도 화소 하나보다 가늘어지지 않게 하되, 그만큼 옅게 한다
	float s2 = max(s, d * 0.0014);
	v_a = min(s / s2, 1.0) * smoothstep(0.35, 1.0, d) * (1.0 - smoothstep(0.38, 0.5, max(abs(p.x - cam.x) / box.x, abs(p.z - cam.z) / box.z)));
	VERTEX = p + INV_VIEW_MATRIX[0].xyz * (UV.x - 0.5) * 2.0 * s2 + INV_VIEW_MATRIX[1].xyz * (UV.y - 0.5) * 2.0 * s2;
}

void fragment() {
	float r = length(UV - 0.5) * 2.0;
	ALBEDO = flake_col;
	ALPHA = (1.0 - smoothstep(0.45, 1.0, r)) * v_a * 0.9;
}
