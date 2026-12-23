// 풀밭의 얼룩: 풀잎(grass.gdshader)과 그 밑의 땅(terrain.gdshader)이 같은 자리에서 같은 색으로 바뀌게 함께 쓴다.
// 참고 그림(farm-summer.jpg)의 풀밭은 색도(C)의 중앙값이 36~38이고, 짙은 풀과 마른 풀이 4~17 m 크기로 섞여 색상각이
// 12~17도에 걸친다. 전의 풀밭은 색도가 44.5로 진하고 색상각이 9도에만 걸쳐서 어디나 같은 연두색이었다. (#31, Claude가 정한 결정)
vec3 meadow_tint(sampler2D na, vec2 xz, vec3 col) {
	float d = texture(na, xz * 0.019 + vec2(0.17, 0.53)).r * 0.55 + texture(na, xz * 0.083 + 0.29).r * 0.45;
	float lush = 1.0 - smoothstep(0.38, 0.51, d); // 물기가 있는 자리: 짙고 덜 누런 풀
	float straw = smoothstep(0.52, 0.66, d) * (1.0 - spring_amount * 0.9); // 마른 자리: 씨가 여문 누런 풀. 봄에는 없다
	float y = dot(col, vec3(0.30, 0.59, 0.11));
	col = mix(vec3(y), col, 0.93);
	col = mix(col, col * vec3(0.62, 0.78, 0.72), lush * 0.85);
	col = mix(col, y * vec3(1.32, 1.10, 0.48), straw * 0.55);
	return season_green(col, smoothstep(0.34, 0.60, d), 0.88);
}
