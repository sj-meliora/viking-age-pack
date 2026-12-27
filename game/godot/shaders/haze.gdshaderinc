// 낮은 곳에 짙은 공기 (#29, Claude가 정한 결정): 엔진의 안개는 높이와 상관없이 고르게 낀다. 눈높이에서 건너편을 볼 때 알맞게
// 넣으면, 산을 올려다볼 때는 꼭대기까지 잿빛 막이 덮였다(독립 평가자 둘의 지적). 실제 공기는 물 위에 짙고 올라갈수록 옅다.
// 그래서 엔진의 안개는 옅게 두고, 짙기가 높이 haze_h마다 1/e로 주는 공기를 먼 땅과 숲, 물에 더한다.
global uniform vec4 haze; // rgb: 공기의 빛(선형), a: 물높이에서 1 m마다 가리는 정도. 날씨마다 world.gd가 넣는다
const float HAZE_H = 350.0;

// 카메라에서 wp까지 가는 길에 낀 공기의 양 (0~1)
float haze_only(vec3 wp, vec3 cam) {
	float y = max(wp.y, 0.0) / HAZE_H;
	float mean = y < 0.01 ? 1.0 : (1.0 - exp(-y)) / y; // 길을 따라 평균한 짙기
	return 1.0 - exp(-haze.a * mean * max(distance(wp, cam) - 60.0, 0.0));
}

// 아침의 물안개 (#40, Claude가 정한 결정): 물 위에 얇게 깔린 안개. 짙기는 높이 MIST_H마다 1/e로 준다. 눈높이가 안개 속에 있어서
// 가까운 물은 맑고, 멀수록 물과 벽의 밑동이 안개에 잠긴다. 뭉치고 흐르는 모양은 mist_bank.gdshader의 띠가 맡는다.
global uniform vec4 mist;     // rgb: 안개의 빛 (선형), a: 물높이에서 1 m마다 가리는 정도 (0이면 없음)
global uniform vec4 mist_sun; // rgb: 해를 마주 볼 때 더하는 빛, a: 빛줄기의 세기
const float MIST_H = 11.0;
// 빛줄기와 오로라의 시계(s). TIME을 쓰지 않는다: 하늘의 셰이더가 TIME이나 POSITION을 한 번이라도 읽으면, 엔진이 땅을 비추는
// 하늘빛의 큐브맵(256x256 여섯 면과 그 밉맵)을 화면을 그릴 때마다, 물에 비친 그림을 그릴 때마다 다시 굽는다 (#26)
global uniform float haze_time;

float mist_amount(vec3 wp, vec3 cam) {
	if (mist.a <= 0.0) return 0.0;
	float a = max(cam.y, 0.0) / MIST_H;
	float b = max(wp.y, 0.0) / MIST_H;
	float d = b - a;
	float mean = abs(d) < 0.02 ? exp(-a) : (exp(-a) - exp(-b)) / d;
	return 1.0 - exp(-mist.a * mean * max(distance(wp, cam) - 25.0, 0.0));
}

vec3 mist_rgb(vec3 v, vec3 to_sun) {
	float s = max(dot(v, to_sun), 0.0);
	return mist.rgb + mist_sun.rgb * (0.25 * s * s + 0.75 * pow(s, 8.0));
}

// 빛줄기: 낮은 해에서 부챗살로 퍼지는 옅은 무늬. 보는 방향만으로 정해지므로 하늘과 산에 끊김 없이 이어진다
vec3 mist_shafts(vec3 v, vec3 to_sun) {
	if (mist_sun.a <= 0.0) return vec3(0.0);
	float c = dot(v, to_sun);
	if (c < 0.2) return vec3(0.0);
	vec3 r = normalize(cross(vec3(0.0, 1.0, 0.0), to_sun));
	vec3 u = cross(to_sun, r);
	float ph = atan(dot(v, u), dot(v, r));
	float t = haze_time * 0.02;
	float n = sin(ph * 9.0 + t) * sin(ph * 14.0 - t * 1.7 + 1.3) + 0.6 * sin(ph * 23.0 + t * 2.3 + 0.5) * sin(ph * 5.0 - t * 0.6);
	float beam = smoothstep(0.05, 0.95, 0.5 + 0.5 * n);
	return mist_sun.rgb * mist_sun.a * beam * smoothstep(0.2, 0.96, c) * smoothstep(1.0, 0.997, c);
}

float haze_amount(vec3 wp, vec3 cam) {
	return 1.0 - (1.0 - haze_only(wp, cam)) * (1.0 - mist_amount(wp, cam));
}

// 해가 낮을 때의 공기 (#39): 해가 있는 쪽의 공기는 햇살을 앞으로 흩어 노을빛으로 빛나고, 해를 등진 쪽은 푸르고 어둡다.
// 늦은 오후에는 haze_sun이 0이고 haze_back이 1이라서 전과 같다. lit은 그 자리에 드는 볕(산의 그늘이면 0)이다.
global uniform vec3 haze_sun;  // 해 쪽에 더하는 빛 (선형)
global uniform vec3 haze_back; // 해를 등진 쪽에 곱하는 빛깔
global uniform vec4 haze_az;   // xy: 해가 있는 쪽 (x, z), z: 산의 그늘에 잠긴 공기를 어둡게 하는 정도

global uniform vec3 haze_dir;  // 해가 있는 쪽 (world.gd의 sky_sun과 같다)

vec3 haze_rgb(vec3 wp, vec3 cam, float lit) {
	vec2 v = normalize(wp.xz - cam.xz + vec2(1e-4));
	float s = max(0.5 + 0.5 * dot(v, haze_az.xy), 0.0); // 0보다 작아지면 pow가 NaN이 된다
	vec3 c = haze.rgb * mix(haze_back, vec3(1.0), smoothstep(0.0, 0.85, s)) + haze_sun * pow(s, 6.0);
	c *= mix(1.0, mix(0.72, 1.0, lit), haze_az.z);
	if (mist.a > 0.0) { // 두 공기를 가린 만큼의 비율로 섞는다
		float m = mist_amount(wp, cam);
		float h = haze_only(wp, cam);
		vec3 d = normalize(wp - cam);
		float all = max(1.0 - (1.0 - h) * (1.0 - m), 1e-4);
		c = mix(c, mist_rgb(d, haze_dir), clamp(m / all, 0.0, 1.0));
		c += mist_shafts(d, haze_dir) * (1.0 - exp(-distance(wp, cam) / 700.0)) / max(all, 0.25);
	}
	return c;
}

// 원해의 공기 (#76): 집의 공기는 1 km 앞의 벽에 맞춰 짙다. 원해의 산은 4~9 km 밖이라 같은 짙기로는 하얗게 묻힌다
const float SEA_AIR = 0.42;
float sea_haze(vec3 wp, vec3 cam) {
	return 1.0 - pow(1.0 - haze_amount(wp, cam), SEA_AIR);
}
