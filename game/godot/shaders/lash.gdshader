// 속눈썹. 가닥이 화소보다 가늘어서 폭을 그대로 그리면 점으로 끊겼다. 폭을 화소에 맞춰 벌리고, 벌린 만큼 옅게 섞는다.
// 법선에는 가닥의 방향, UV에는 [왼쪽 0, 가운데 0.5, 오른쪽 1 / 뿌리 0에서 끝 1]이 들어 있다 (pipeline/people/export.py의 wisps)
shader_type spatial;
render_mode cull_disabled, blend_mix, depth_draw_never, shadows_disabled, specular_disabled;

uniform vec4 color : source_color = vec4(0.22, 0.15, 0.12, 1.0);
uniform float root = 0.00016;   // 뿌리의 폭의 절반 (m)
uniform float spread = 1.0;     // 화소에 맞춰 벌리는 폭의 절반 (화소)
uniform float lit = 0.35;       // 해의 빛을 받는 몫

varying float v_side;
varying float v_cover;

void vertex() {
	v_side = UV.x * 2.0 - 1.0;
	v_cover = 1.0;
	if (abs(v_side) > 0.5) {
		vec3 p = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
		vec3 d = normalize(mat3(MODELVIEW_MATRIX) * NORMAL);
		vec3 across = cross(d, -normalize(p));
		float l = length(across);
		float own = root * (1.0 - 0.85 * UV.y * UV.y);
		float want = max(own, spread * 2.0 * -p.z / (PROJECTION_MATRIX[1][1] * VIEWPORT_SIZE.y));
		v_cover = min(2.0 * own / want, 1.0);
		p += across / max(l, 1e-3) * v_side * want;
		VERTEX = (inverse(MODELVIEW_MATRIX) * vec4(p, 1.0)).xyz;
	}
}

void fragment() {
	NORMAL = VIEW;
	ALBEDO = color.rgb;
	ROUGHNESS = 1.0;
	ALPHA = color.a * v_cover * (v_cover < 0.999 ? 1.0 - abs(v_side) : 1.0);
}

void light() {
	DIFFUSE_LIGHT += LIGHT_COLOR / PI * ATTENUATION * lit;
}
