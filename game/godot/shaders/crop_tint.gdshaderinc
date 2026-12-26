// 먼 밭의 색: 윗면(crop_field)과 이삭 띠(crop_edge)가 함께 쓴다. 같은 식이라 띠의 무늬가 사라지는 거리에서 둘의 색이 이어진다. (#19)
// noise_a, noise_b, wind_strength, gust_wave가 앞에 있어야 한다.
uniform vec3 barley_tint = vec3(1.04, 1.10, 1.28); // 가까운 줄기의 화면 색과 맞춘다. 맞추기 전에는 25 m 밖이 더 주황빛이라 경계가 보였다

uniform float far_rows = 1.0; // 78 m 밖에도 띠를 세우고 먼 밭의 색을 가라앉힌다 (시험용: --far_rows=0이면 전과 같다)

// 멀리서 본 밭: 고른 노란 판이 화면에서 가장 밝은 조각이 되어 떠 보였다(독립 평가자 둘). 멀수록 줄기 사이의 그늘이 섞여 어둡고 덜 노랗다 (#19)
vec3 far_tone(vec3 c, float d) {
	return c * mix(vec3(1.0), vec3(0.80, 0.81, 0.86), far_rows * smoothstep(38.0, 85.0, d));
}
// 멀수록 띠를 크게 세워서, 띠의 높이가 화소 몇 개로 남게 한다
float far_big(float d) {
	return 1.0 + far_rows * 1.5 * smoothstep(45.0, 100.0, d);
}

uniform float far_gain = 1.30; // 줄기가 선 자리의 화면 밝기에 맞춘다 (잰 값: 줄기 204, 178, 116, 먼 밭 172, 151, 96)

vec3 field_tint(vec3 c, float kind, vec2 p) {
	c *= mix(barley_tint, vec3(1.0), kind);
	float wave = gust_wave(noise_a, p);
	float big = texture(noise_a, p * 0.017 + 0.3).r;
	float mid = texture(noise_b, p * 0.06).r;
	// 바람이 지나가는 자리의 이삭은 누워서 옆면이 빛난다. 익은 정도도 자리마다 다르다
	c *= mix(0.86, 1.10, smoothstep(0.3, 0.7, big)) * mix(0.88, 1.10, mid) * (1.0 + 0.42 * wave * wind_strength);
	return mix(c, c * vec3(0.90, 1.02, 0.80), smoothstep(0.55, 0.8, mid) * 0.6);
}

// 이삭 띠의 무늬의 세기: 띠의 높이(0.23 m)가 화면에서 몇 화소인지로 정한다. 띠가 화소만큼 얇아지는 거리에서는 고른 색으로 바꿔서
// 멀리서 지글거리지 않게 한다. f는 1 m를 1 m 앞에서 볼 때의 화소다
float row_k(float d, float f) {
	return smoothstep(1.6, 4.2, 0.23 * far_big(d) / d * f);
}
