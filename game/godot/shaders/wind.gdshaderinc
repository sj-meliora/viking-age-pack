// 바람이 지나가는 결: 풀, 이삭, 나뭇잎, 풀밭의 칠이 같은 때에 같은 자리에서 눕고 밝아지게 함께 쓴다 (#32, Claude가 정한 결정).
// 바람의 방향(동남동)으로 5 m쯤, 옆으로 15 m쯤인 띠가 3 m/s로 흘러가고, 40 m 넓이의 세찬 자리에서만 뚜렷하다.
// 빠르게 떨리는 무늬는 폰에서 깜박임으로 보이므로 넓고 느린 띠만 쓴다. 0이면 잔잔하고 1이면 가장 많이 눕는다.
const vec2 WIND_DIR = vec2(0.872, 0.490);
float wind_wave(sampler2D na, vec2 xz) {
	float t = TIME;
	vec2 q = vec2(dot(xz, WIND_DIR), dot(xz, vec2(-WIND_DIR.y, WIND_DIR.x)));
	float strong = smoothstep(0.40, 0.62, texture(na, xz * 0.0085 - WIND_DIR * t * 0.0204).r);
	float band = smoothstep(0.38, 0.66, texture(na, vec2(q.x * 0.060 - t * 0.174, q.y * 0.022)).r);
	return band * mix(0.25, 1.0, strong);
}
