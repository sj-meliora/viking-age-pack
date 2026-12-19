// 풀잎 다발: 바람에 흔들리고, 주인공이 지나가면 옆으로 눕는다.
// 색은 참고 그림(references/farm-spring.jpg)의 풀밭처럼 채도가 낮은 누런 풀빛이다.
// 메시의 UV.y는 잎의 높이(0은 뿌리, 1은 끝), INSTANCE_CUSTOM은 다발마다의 무작위 값이다.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords, diffuse_lambert_wrap, specular_schlick_ggx;

global uniform vec3 hero_pos;
global uniform float wind_strength;

uniform vec3 base_color : source_color = vec3(0.19, 0.21, 0.07);
uniform vec3 tip_a : source_color = vec3(0.40, 0.44, 0.14);
uniform vec3 tip_b : source_color = vec3(0.50, 0.50, 0.17);
uniform vec3 dry : source_color = vec3(0.60, 0.55, 0.29);
uniform sampler2D patch_noise : repeat_enable, filter_linear_mipmap;
uniform float fade_start = 16.0;
uniform float fade_end = 26.0;

varying float v_h;
varying vec3 v_col;

void vertex() {
	vec3 wpos = VERTEX; // world_vertex_coords: VERTEX는 세계 좌표다
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = UV.y;
	v_h = h;
	float rnd = INSTANCE_CUSTOM.r;

	// 멀어지면 잎을 줄여서, 풀이 끝나는 자리가 갑자기 보이지 않게 한다
	float cam_d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float shrink = 1.0 - smoothstep(fade_start, fade_end, cam_d);

	// 바람: 크게 밀려오는 물결과 잎마다의 작은 떨림
	float t = TIME;
	float gust = texture(patch_noise, root.xz * 0.025 + vec2(t * 0.035, t * 0.02)).r;
	float wave = sin(t * 1.9 + dot(root.xz, vec2(0.35, 0.22)) + rnd * 6.28) * 0.5 + 0.5;
	float flutter = sin(t * 7.0 + rnd * 40.0) * 0.15;
	float bend = (gust * 1.3 + wave * 0.5 + flutter) * wind_strength;
	vec2 wind_dir = normalize(vec2(0.8, 0.45));
	vec3 off = vec3(wind_dir.x, 0.0, wind_dir.y) * bend * 0.07;

	// 주인공이 밟고 지나가면 다발이 바깥으로 눕는다
	vec2 away = root.xz - hero_pos.xz;
	float d = length(away);
	float push = (1.0 - smoothstep(0.15, 0.62, d));
	off.xz += normalize(away + vec2(1e-4)) * push * 0.14;
	off.y -= push * 0.07;

	float hh = h * h;
	wpos += off * hh;
	wpos.y = root.y + (wpos.y - root.y) * shrink;
	VERTEX = wpos;

	// 잎의 빛: 다발마다 끝의 색과 마른 정도가 조금씩 다르다
	float patchv = texture(patch_noise, root.xz * 0.045).r;
	vec3 tip = mix(tip_a, tip_b, clamp(patchv * 1.4 - 0.2 + (rnd - 0.5) * 0.4, 0.0, 1.0));
	tip = mix(tip, dry, smoothstep(0.68, 0.9, patchv + rnd * 0.12) * 0.4);
	v_col = tip;
	// 빛을 받는 방향은 잎의 면보다 위쪽에 가깝게 해서, 잎이 면마다 번쩍이지 않게 한다
	NORMAL = normalize(mix(NORMAL, vec3(0.0, 1.0, 0.0), 0.65));
}

void fragment() {
	// 양면으로 그리는 잎의 뒷면도 앞면과 같은 법선을 쓴다 (Godot은 뒷면의 법선을 뒤집는다)
	if (!FRONT_FACING) NORMAL = -NORMAL;
	float h = v_h;
	vec3 col = mix(base_color, v_col, smoothstep(0.0, 0.85, h));
	// 다발의 아래쪽은 서로 가려서 어둡다
	float ao = mix(0.55, 1.0, smoothstep(0.0, 0.7, h));
	ALBEDO = col * ao;
	ROUGHNESS = 0.85;
	SPECULAR = 0.12;
	BACKLIGHT = v_col * 0.3 * h;
	AO = ao;
}
