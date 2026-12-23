// 숲 비탈의 고사리: 칠만으로는 덤불의 윤곽이 서지 않아서, 가벼운 메시로 심는다. (#28, Claude가 정한 결정)
// UV.y는 잎의 높이(0은 뿌리, 1은 끝), INSTANCE_CUSTOM.r은 포기마다의 무작위 값이다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://shaders/review_mask.gdshaderinc"
#include "res://shaders/season.gdshaderinc"
global uniform float wind_strength;
uniform vec3 fern_lo : source_color = vec3(0.150, 0.175, 0.080);
uniform vec3 fern_hi : source_color = vec3(0.310, 0.355, 0.160);
uniform vec3 fern_dry : source_color = vec3(0.390, 0.330, 0.190); // 물들기 시작한 포기

varying float v_h;
varying vec3 v_lo;
varying vec3 v_hi;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float r = INSTANCE_CUSTOM.r;
	v_h = UV.y;
	float sway = sin(TIME * 1.7 + dot(root.xz, vec2(0.35, 0.22)) + r * 6.28) * 0.02 * UV.y * wind_strength;
	VERTEX.xz += vec2(0.8, 0.45) * sway;
	v_lo = fern_lo;
	v_hi = mix(fern_hi, fern_dry, smoothstep(0.78, 0.98, r) * 0.7) * mix(0.75, 1.12, fract(r * 7.3));
	// 고사리는 서리를 맞으면 녹슨 갈색이 되고, 봄에는 키가 작은 연두색이다
	if (autumn_amount > 0.001) {
		v_lo = mix(v_lo, dot(v_lo, vec3(0.30, 0.59, 0.11)) * vec3(1.70, 0.80, 0.30), autumn_amount * 0.8);
		v_hi = mix(v_hi, dot(v_hi, vec3(0.30, 0.59, 0.11)) * mix(vec3(1.95, 0.74, 0.20), vec3(1.55, 0.92, 0.24), fract(r * 3.7)), autumn_amount * 0.9);
	}
	if (spring_amount > 0.001) {
		v_hi = season_green(v_hi, r, 0.8);
		VERTEX = mix(VERTEX, root, 0.38 * spring_amount);
	}
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.45));
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	float t = smoothstep(0.1, 0.95, v_h);
	ALBEDO = mix(v_lo, v_hi, t) * mix(0.62, 1.0, t);
	ROUGHNESS = 0.9;
	SPECULAR = 0.08;
	BACKLIGHT = v_hi * 0.25 * t;
	AO = mix(0.6, 1.0, t);
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; EMISSION = rm_color(RM_GRASS); }
}
