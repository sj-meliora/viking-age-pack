// 낮은 곳에 짙은 공기 (#29, Claude가 정한 결정): 엔진의 안개는 높이와 상관없이 고르게 낀다. 눈높이에서 건너편을 볼 때 알맞게
// 넣으면, 산을 올려다볼 때는 꼭대기까지 잿빛 막이 덮였다(독립 평가자 둘의 지적). 실제 공기는 물 위에 짙고 올라갈수록 옅다.
// 그래서 엔진의 안개는 옅게 두고, 짙기가 높이 haze_h마다 1/e로 주는 공기를 먼 땅과 숲, 물에 더한다.
global uniform vec4 haze; // rgb: 공기의 빛(선형), a: 물높이에서 1 m마다 가리는 정도. 날씨마다 world.gd가 넣는다
const float HAZE_H = 350.0;

// 카메라에서 wp까지 가는 길에 낀 공기의 양 (0~1)
float haze_amount(vec3 wp, vec3 cam) {
	float y = max(wp.y, 0.0) / HAZE_H;
	float mean = y < 0.01 ? 1.0 : (1.0 - exp(-y)) / y; // 길을 따라 평균한 짙기
	return 1.0 - exp(-haze.a * mean * max(distance(wp, cam) - 60.0, 0.0));
}

// 해가 낮을 때의 공기 (#39): 해가 있는 쪽의 공기는 햇살을 앞으로 흩어 노을빛으로 빛나고, 해를 등진 쪽은 푸르고 어둡다.
// 늦은 오후에는 haze_sun이 0이고 haze_back이 1이라서 전과 같다. lit은 그 자리에 드는 볕(산의 그늘이면 0)이다.
global uniform vec3 haze_sun;  // 해 쪽에 더하는 빛 (선형)
global uniform vec3 haze_back; // 해를 등진 쪽에 곱하는 빛깔
global uniform vec4 haze_az;   // xy: 해가 있는 쪽 (x, z), z: 산의 그늘에 잠긴 공기를 어둡게 하는 정도

vec3 haze_rgb(vec3 wp, vec3 cam, float lit) {
	vec2 v = normalize(wp.xz - cam.xz + vec2(1e-4));
	float s = max(0.5 + 0.5 * dot(v, haze_az.xy), 0.0); // 0보다 작아지면 pow가 NaN이 된다
	vec3 c = haze.rgb * mix(haze_back, vec3(1.0), smoothstep(0.0, 0.85, s)) + haze_sun * pow(s, 6.0);
	return c * mix(1.0, mix(0.72, 1.0, lit), haze_az.z);
}
