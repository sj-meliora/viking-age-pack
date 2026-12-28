// 뱃머리가 물을 내리칠 때 솟는 물의 막 (#78, Claude가 정한 결정). spray.gd가 때와 세기를 정한다.
// 흩어진 조각만으로는 덩어리로 보이지 않는다. 막의 점 하나하나가 물방울처럼 포물선을 그리며, 막은 솟는 동안 이어져 있다가
// 나이가 들수록 구멍이 나고 찢어져 떨어진다. 이물에서는 거의 곧게 솟고, 뒤로 갈수록 옆으로 낮게 퍼져서 뒤에서 보면 부채 모양이다.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled, diffuse_lambert_wrap, specular_disabled;

uniform float age = 9.0;    // 내리친 뒤 (초)
uniform float power = 1.0;  // 세기 0~1
uniform float seed = 0.0;
uniform float lean = 0.0;   // 좌우의 치우침
uniform float speed = 7.0;  // 가장 빠른 물의 빠르기 (m/s). 배가 크면 빠르다
uniform vec2 hull = vec2(2.55, 0.62); // 물선의 반길이와 반폭
uniform vec2 rail = vec2(0.80, 3.1);  // 뱃전의 반폭과 반길이. 막이 배 안에서 솟지 않게 한다
uniform vec3 drift = vec3(0.0); // 바람이 미는 가속도 (배의 자리로)
uniform float slip = 2.0;   // 막이 솟는 동안 배가 막을 앞질러 가는 빠르기
uniform float froth = 1.0;  // 밤의 물거품의 밝기
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;

// 작은 막은 짧게 솟고 빨리 떨어진다. 물이 솟아 나오는 동안과 찢어지는 때를 막의 빠르기에 맞춘다

varying vec4 bit; // 이물에서 뒤로(0~1), 먼저 솟은 물에서 나중 물로(0~1), 이 물의 나이, 층
varying float away; // 좌우와 층마다 다른 수

void vertex() {
	float u = UV.x;
	float s = UV.y;
	float side = UV2.x;
	float layer = UV2.y;
	float own = seed + side * 0.23 + layer * 0.41;
	float span = clamp(0.034 * speed, 0.14, 0.40);
	float t0 = s * span + layer * span * 0.26;
	float a = max(age - t0, 0.0);
	// 막의 윗자락은 느슨하게만 굽이친다. 크게 다르게 하면 얼음 조각처럼 뾰족해진다. 물줄기의 끝은 fragment가 가른다
	float f1 = textureLod(noise_b, vec2(u * 0.22 + own * 3.1, own), 0.0).r;
	float f2 = textureLod(noise_b, vec2(u * 0.71 + own * 1.7, own * 2.3), 0.0).r;
	float finger = 0.72 + 0.36 * f1 + 0.20 * f2;
	float rise = mix(1.42, 0.50, u); // 솟는 각 (라디안)
	float v = speed * mix(0.78, 1.0, power) * finger * (1.0 - 0.50 * s) * (1.0 - 0.28 * layer) * (1.0 + side * lean);
	vec3 dir = vec3(side * cos(rise), sin(rise), mix(0.30, 0.02, u));
	float z = hull.x * (1.0 - 0.60 * u);
	float x = hull.y * max(1.0 - pow(z / hull.x, 2.05), 0.0) + 0.10;
	float far = (1.0 - exp(-0.55 * a)) / 0.55; // 공기에 막혀 느려진다
	vec3 p = vec3(side * x, 0.0, z + slip * min(t0, age)) + dir * v * far + drift * a * a * 0.5;
	p.y -= 4.9 * a * a;
	float along = p.z - slip * age; // 지금의 배에서 본 앞뒤 자리
	float lim = rail.x * pow(max(1.0 - pow(min(abs(along) / rail.y, 1.0), 2.3), 0.0), 0.8) + 0.12;
	lim *= 1.0 - smoothstep(rail.x * 0.9, rail.x * 1.8, p.y); // 뱃전보다 높이 솟은 물은 배 위로 넘어온다
	p.x = side * max(abs(p.x), lim);
	VERTEX = p;
	bit = vec4(u, s, a, layer);
	away = own;
}

void fragment() {
	float u = bit.x;
	float s = bit.y;
	float a = bit.z;
	// 무늬는 물에 붙어 다닌다. 솟는 쪽으로 늘여서 물줄기로 보이게 한다
	float big = texture(noise_b, vec2(u * 0.80 + away * 5.3, s * 0.30 - away)).r;
	float mid = texture(noise_b, vec2(u * 2.70 + away * 2.1, s * 0.85 + away * 3.7)).r;
	float fine = texture(noise_b, vec2(u * 6.50 - away, s * 2.60 + away)).r;
	float old = smoothstep(0.13, 1.05, a / (speed * 0.204)); // 솟았다가 떨어지는 시간(2v/g)에 견준 나이
	float n = big * mix(0.34, 0.22, old) + mid * 0.36 + fine * mix(0.30, 0.42, old); // 늙을수록 잘게 부서진다
	float jet = texture(noise_b, vec2(u * 3.40 + away * 1.3, away * 7.7 + s * 0.12)).r; // 물줄기마다 끝까지 간 길이가 다르다
	float tear = mix(0.16, 0.56, old); // 나이가 들수록 구멍이 넓어진다
	tear += 0.30 * smoothstep(0.42, 0.0, s + (jet - 0.5) * 0.8); // 윗자락은 줄기로 갈라지며 옅어진다
	tear += 0.10 * smoothstep(0.70, 1.0, u);
	tear += 0.55 * smoothstep(0.20, 0.0, u + (big - 0.5) * 0.35); // 이물 쪽 가장자리도 찢어 둔다. 그대로 두면 자로 자른 듯한 변이 보인다
	float soft = mix(0.20, 0.34, old); // 흩어지면서 가장자리가 흐려진다
	float body = smoothstep(tear, tear + soft, n);
	body *= smoothstep(1.0, 0.84, u) * smoothstep(1.0, 0.72, s) * smoothstep(0.0, 0.05, a);
	// 두꺼운 곳은 희고, 얇은 곳과 굽이의 그늘은 물빛이 돈다
	float thick = smoothstep(0.0, 0.30, n - tear) * 0.50 + smoothstep(0.34, 0.66, big) * 0.32 + smoothstep(0.36, 0.66, mid) * 0.18;
	ALBEDO = mix(vec3(0.48, 0.58, 0.63), vec3(0.94, 0.97, 0.99), thick) * froth;
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz + vec3(0.0, 0.0, 0.35));
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	ALPHA = body * mix(0.94, 0.34, old) * smoothstep(0.0, 0.35, power);
}
