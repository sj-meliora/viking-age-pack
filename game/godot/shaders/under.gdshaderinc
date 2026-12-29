// 물속의 것을 물낯에 겹쳐 그린다 (#77, Claude가 정한 결정). 원해의 물은 불투명해서 물속의 물고기와 줄이 가려진다. 그래서 물 밑의
// 화소는 눈에서 그 화소를 보는 선이 물낯을 지나는 자리의 깊이를 쓴다. 뱃전이 그 앞에 있으면 그대로 가린다.
// 솟는 물의 높이는 줄이 물에 드는 자리의 접평면으로 어림한다 (fishing.gd가 프레임마다 넣는다).
uniform vec3 water_at = vec3(0.0); // 줄이 물에 드는 자리
uniform vec2 water_sl = vec2(0.0); // 그 자리의 물낯의 기울기

// 물속으로 들어간 깊이 (m). 물 위는 음수다
float under_water(vec3 p) {
	return water_at.y + dot(water_sl, p.xz - water_at.xz) - p.y;
}

// 물낯에서 눈 쪽으로 6 cm 당긴 자리: 접평면과 실제 물결의 차이만큼 물에 묻히지 않게 한다
vec3 on_water(vec3 p, vec3 cam) {
	float a = under_water(cam), b = under_water(p);
	vec3 q = mix(cam, p, clamp(a / min(a - b, -1e-4), 0.0, 1.0));
	return q + normalize(cam - q) * 0.06;
}

float depth_of(vec3 q, mat4 view, mat4 proj) {
	vec4 c = proj * (view * vec4(q, 1.0));
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	return c.z / c.w * 0.5 + 0.5;
#else
	return c.z / c.w;
#endif
}
