// 바람: 대체로 잔잔하고, 가끔 한두 번 센 바람이 농장을 쓸고 지나간다 (#32, Claude가 정한 결정).
// 전에는 5 m쯤 되는 띠가 끊임없이 흘러가서, 사용자가 "너무 규칙적으로 계속 부는게 이상해"라고 했다. 이제 world.gd가 바람이 부는
// 때와 자리를 정해 앞머리의 자리를 넣어 주고, 풀, 이삭, 채소, 나무의 잎, 풀밭의 칠이 이 식을 함께 읽어 같은 때에 눕고 밝아진다.
// - 앞머리는 곧지 않고 굽어 있다. 닿으면 0.6초쯤에 확 눕고, 지나간 뒤 3초쯤에 걸쳐 천천히 일어선다.
// - 옆으로는 센 자리와 약한 자리가 갈마든다.
const vec2 WIND_DIR = vec2(0.872, 0.490);
global uniform vec4 gust_a; // x: 앞머리의 자리(바람 방향으로 잰 m), y: 세기(0이면 없다), z: 무늬의 씨앗
global uniform vec4 gust_b; // 뒤따르는 둘째 바람

float gust_front(sampler2D na, vec2 q, vec4 g) {
	if (g.y <= 0.001) return 0.0;
	float warp = (texture(na, vec2(q.y * 0.0075 + g.z, 0.31 + g.z)).r - 0.5) * 26.0;
	float d = g.x + warp - q.x; // 앞머리가 지나간 뒤의 거리
	if (d <= 0.0 || d > 70.0) return 0.0;
	float env = smoothstep(0.0, 4.5, d) * exp(-max(d - 5.0, 0.0) / 11.0);
	// 앞머리를 따라가는 결: 센 줄기와 약한 줄기가 바람과 함께 흘러간다
	float streak = texture(na, vec2((q.x - g.x) * 0.030 + g.z, q.y * 0.024)).r;
	return g.y * env * mix(0.45, 1.15, smoothstep(0.34, 0.66, streak));
}

// 지나가는 센 바람만 (0~1쯤). 잔잔할 때에는 0이다. 밝기는 이 값으로만 바꾼다
float gust_wave(sampler2D na, vec2 xz) {
	if (gust_a.y + gust_b.y <= 0.001) return 0.0;
	vec2 q = vec2(dot(xz, WIND_DIR), dot(xz, vec2(-WIND_DIR.y, WIND_DIR.x)));
	return min(max(gust_front(na, q, gust_a), gust_front(na, q, gust_b)), 1.0);
}

// 잔잔할 때에도 남는 약한 바람 (0~0.16): 넓고 느리게 옮겨 다닌다
float breeze(sampler2D na, vec2 xz) {
	return 0.16 * smoothstep(0.36, 0.66, texture(na, xz * 0.016 - WIND_DIR * TIME * 0.018).r);
}

float wind_wave(sampler2D na, vec2 xz) {
	return min(gust_wave(na, xz) + breeze(na, xz), 1.0);
}
