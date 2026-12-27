// 갈매기가 내리꽂은 자리에서 튀는 물 (#80, Claude가 정한 결정). 새와 같은 식으로 때와 자리를 정한다. 튀지 않는 동안에는 크기가 0이다.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, world_vertex_coords, shadows_disabled, diffuse_lambert_wrap, specular_disabled;
#include "res://shaders/flock.gdshaderinc"
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
const float LIFE = 1.15;
varying vec3 v_bit; // 나이(0~1), 저마다 다른 수, 세기

void vertex() {
	vec3 home = MODEL_MATRIX[3].xzy;
	vec4 c = INSTANCE_CUSTOM;
	float hit = since_hit(c, now);
	float sit = max(step(0.5, c.a), 1.0 - smoothstep(0.55 * c.r, 0.55 * c.r + 0.40, awake));
	float age = hit / LIFE;
	if (age <= 0.0 || age >= 1.0 || sit > 0.01) {
		VERTEX = vec3(0.0, -200.0, 0.0);
		v_bit = vec3(0.0);
	} else {
		vec3 p = fly(home, c, now - hit); // 닿은 자리
		p.xz = dodge(p.xz);
		p.y = sea_y(p.xz);
		float d = distance(p, CAMERA_POSITION_WORLD);
		float k = swell(d, 0.4);
		vec2 u = UV * 2.0 - 1.0;
		vec3 right = normalize(INV_VIEW_MATRIX[0].xyz * vec3(1.0, 0.0, 1.0));
		float tall = 0.95 * (1.0 - pow(1.0 - min(age * 2.2, 1.0), 2.0)) * (1.0 - 0.45 * smoothstep(0.45, 1.0, age));
		float wide = mix(0.16, 0.52, sqrt(age));
		VERTEX = p + (right * u.x * wide + vec3(0.0, 1.0, 0.0) * ((1.0 - UV.y) * tall - 0.08)) * k;
		v_bit = vec3(age, c.r + floor(now / c.g) * 0.137, 1.0);
	}
	NORMAL = vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec2 q = vec2(UV.x * 2.0 - 1.0, 1.0 - UV.y);
	// 위로 뻗은 물줄기와 잔 물방울
	float n = texture(noise_b, UV * vec2(0.42, 0.10) + vec2(v_bit.y * 7.1, v_bit.y * 3.3 + v_bit.x * 0.10)).r * 0.45 + texture(noise_b, UV * vec2(1.15, 0.80) + vec2(v_bit.y * 2.7, v_bit.y * 9.1)).r * 0.55;
	float body = (1.0 - smoothstep(0.35, 1.0, abs(q.x) / mix(1.0, 0.55, q.y))) * (1.0 - smoothstep(0.55, 1.0, q.y));
	float edge = mix(0.22, 0.52, v_bit.x) + 0.22 * q.y;
	ALBEDO = vec3(0.66, 0.70, 0.72);
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz + vec3(0.0, 0.0, 0.35));
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	ALPHA = smoothstep(edge, edge + 0.34, n) * body * (1.0 - v_bit.x * v_bit.x) * 0.85;
}
