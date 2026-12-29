// 고기 떼 위에 모인 세가락갈매기의 나는 길 (#80, Claude가 정한 결정). 새(flock.gdshader)와 물보라(flock_splash.gdshader)가 함께 읽는다.
// - 한 바퀴: 바람을 거슬러 어군 위를 천천히 지나며 찾고, 바람을 타고 빠르게 되돌아온다. 절반쯤의 바퀴에서 물로 내리꽂는다.
// - 내리꽂기: 5~8 m로 낮춰 날갯짓하며 머물다가, 0.9초에 떨어져 물에 잠겼다가(0.8초) 다시 날아오른다.
// - 폰의 CPU를 쓰지 않으려고 모두 식으로 정한다. flock.gd는 시계와 바람, 배의 자리만 넣는다.
// 인스턴스의 자리: 저마다 맴도는 고리의 가운데(무리의 가운데에서 잰 x, z)와 나는 높이. 기저의 크기는 새의 크기다.
// INSTANCE_CUSTOM: r 저마다 다른 수(0~1), g 한 바퀴의 시간(초), b 고리의 긴 반지름(m, 부호는 도는 쪽), a 0 나는 새 / 1 물에 앉은 새
uniform float now = 0.0;       // 시계(초)
uniform vec2 wind = vec2(1.0, 0.0); // 바람이 가는 쪽
uniform vec3 boat = vec3(0.0, 0.0, 14.0); // 배의 자리 x, z와 비켜 나는 거리(m)
uniform vec4 wave[12];         // sea.gd의 물결: 파수 x, z, 위상, 진폭
uniform float awake = 1.0;     // 1 낮, 0 밤. 밤에는 물에 앉아 쉰다
uniform float grow = 0.0115;   // 멀리서 화소보다 작아지지 않게 1 m마다 키우는 정도
uniform float share = 0.5;     // 내리꽂는 바퀴의 몫
const float HIT = 0.36;        // 한 바퀴에서 물에 닿는 때
const float FALL = 0.9;
const float UNDER = 0.8;

// 멀리서 키우는 비율. 끝까지 비례해서 키우면 1 km 밖의 떼가 한 덩어리로 뭉친다
float swell(float d, float k) {
	float s = d * grow * k;
	return max(1.0, s < 5.5 ? s : 5.5 + (s - 5.5) * 0.30);
}

float hash1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }

float sea_y(vec2 p) {
	vec2 q = p;
	for (int n = 0; n < 2; n++) {
		vec2 o = vec2(0.0);
		for (int i = 0; i < 7; i++) {
			float k = length(wave[i].xy);
			o += wave[i].xy / max(k, 1e-5) * wave[i].w * cos(dot(wave[i].xy, q) + wave[i].z);
		}
		q = p - o;
	}
	float h = 0.0;
	for (int i = 0; i < 7; i++) h += wave[i].w * sin(dot(wave[i].xy, q) + wave[i].z);
	return h;
}

vec2 dodge(vec2 p) {
	vec2 o = p - boat.xy;
	float d = max(length(o), 0.05);
	float R = boat.z;
	return d < R ? boat.xy + o / d * (d + (R - d) * (R - d) / (2.0 * R)) : p;
}

// 물에 닿은 뒤로 흐른 시간(초). 닿기 전은 음수이고, 이번 바퀴에 내리꽂지 않으면 -99다
float since_hit(vec4 c, float t) {
	float s = t / c.g + c.r * 7.0;
	float k = floor(s);
	if (hash1(k * 1.37 + c.r * 91.7) > share) return -99.0;
	return (s - k - HIT) * c.g;
}

// 고리 위의 자리 (물의 높이는 넣지 않는다). home: 고리의 가운데 (월드 x, z), 높이
vec3 fly(vec3 home, vec4 c, float t) {
	float hit = since_hit(c, t);
	float tt = t;
	if (hit > 0.0) tt -= min(hit, UNDER) * (1.0 - smoothstep(UNDER, 4.0, hit)); // 물에 잠긴 동안에는 나아가지 않는다
	float s = fract(tt / c.g + c.r * 7.0);
	float a = TAU * (s + 0.055 * sin(TAU * (s - 0.02))) - 0.6; // 바람을 거스르는 쪽에서 느리다
	float R = abs(c.b);
	float side = sign(c.b);
	vec2 across = vec2(-wind.y, wind.x);
	vec2 drift = vec2(sin(t * 0.043 + c.r * 17.0), cos(t * 0.033 + c.r * 29.0)) * R * 0.35;
	vec2 p = home.xy + wind * (cos(a) * R) + across * (sin(a) * R * 0.42 * side) + drift;
	float y = home.z + 1.4 * sin(t * 0.31 + c.r * 40.0) - 1.2 * cos(a);
	if (hit > -50.0) {
		float low = mix(5.0, 8.0, hash1(c.r * 33.3));
		float hang = mix(y, low, smoothstep(-FALL - 2.6, -FALL - 0.4, hit));
		if (hit < -FALL) y = hang;
		else if (hit < 0.0) { float q = (hit + FALL) / FALL; y = low * (1.0 - q * q); }
		else if (hit < UNDER) y = -0.75 * sin(PI * hit / UNDER) - 0.25;
		else y = mix(-0.25, y, smoothstep(UNDER, UNDER + 4.2, hit)) + 0.5 * smoothstep(UNDER, UNDER + 0.5, hit) * (1.0 - smoothstep(UNDER + 0.5, UNDER + 2.0, hit));
	}
	return vec3(p.x, y, p.y);
}
