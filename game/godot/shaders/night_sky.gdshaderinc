// 밤하늘: 별, 은하수, 달, 오로라 (#41, Claude가 정한 결정). sky.gdshader가 눈에 보이는 하늘에만 더한다.
// - 별은 칸마다 하나씩 흩뿌리고, 화면의 화소 하나보다 작아지지 않게 그린다. 화소보다 작으면 카메라를 돌릴 때마다 켜졌다 꺼진다.
// - 하늘은 북극성(높이각 61.5도)을 축으로 시각에 따라 돈다.
// - 오로라는 피요르드와 나란한 동서 방향의 커튼이다. 커튼의 아랫단과 높이를 방향에서 바로 셈하므로, 여러 겹을 겹쳐 읽는 방법처럼
//   층이 보이거나 무겁지 않다.
global uniform vec4 sky_moon;  // xyz: 달이 있는 쪽, w: 달의 밝기
global uniform vec4 sky_night; // x: 별의 밝기, y: 하늘이 돈 각(라디안), z: 오로라의 세기, w: 맑은 밤에 구름을 걷는 정도

const vec3 POLE = vec3(0.0, 0.8788, -0.4772); // 북위 61.5도의 북극성

vec4 night_hash(vec3 p) {
	vec4 q = fract(vec4(p.xyzx) * vec4(0.1031, 0.1030, 0.0973, 0.1099));
	q += dot(q, q.wzxy + 33.33);
	return fract((q.xxyz + q.yzzw) * q.zywx);
}

vec3 star_layer(vec3 p, float n, float px, float seed, float sharp) {
	vec3 a = abs(p);
	vec2 uv;
	float f;
	if (a.z >= a.x && a.z >= a.y) { uv = p.xy / a.z; f = p.z > 0.0 ? 0.0 : 1.0; }
	else if (a.y >= a.x) { uv = p.xz / a.y; f = p.y > 0.0 ? 2.0 : 3.0; }
	else { uv = p.yz / a.x; f = p.x > 0.0 ? 4.0 : 5.0; }
	vec2 c = floor((uv * 0.5 + 0.5) * n);
	vec4 h = night_hash(vec3(c, f * 17.0 + seed));
	vec2 s = ((c + 0.2 + 0.6 * h.xy) / n) * 2.0 - 1.0;
	vec3 q = f < 1.5 ? vec3(s, f < 0.5 ? 1.0 : -1.0) : (f < 3.5 ? vec3(s.x, f < 2.5 ? 1.0 : -1.0, s.y) : vec3(f < 4.5 ? 1.0 : -1.0, s));
	float mag = pow(h.z, sharp);
	float r = length(p - normalize(q)) / (px * (0.72 + 0.42 * mag));
	vec3 tint = mix(vec3(1.0, 0.86, 0.70), vec3(0.76, 0.86, 1.0), smoothstep(0.15, 0.6, h.w));
	return tint * (mag * exp(-r * r));
}

vec3 night_stars(vec3 d, float px, sampler2D noise) {
	float c = cos(sky_night.y);
	float s = sin(sky_night.y);
	vec3 p = d * c + cross(POLE, d) * s + POLE * dot(POLE, d) * (1.0 - c);
	vec3 col = star_layer(p, 26.0, px, 3.0, 14.0) * 0.55 + star_layer(p, 70.0, px, 11.0, 6.0) * 0.15;
	// 은하수: 옅은 띠와 그 속의 어두운 먼지
	const vec3 mw = vec3(0.7071, 0.5, -0.5);
	float b = dot(p, mw);
	vec3 e1 = normalize(cross(mw, vec3(0.0, 1.0, 0.0)));
	vec3 e2 = cross(mw, e1);
	float lon = atan(dot(p, e2), dot(p, e1)) / 6.2831853;
	float n1 = textureLod(noise, vec2(lon * 2.0, b * 0.6), 2.0).r;
	float n2 = textureLod(noise, vec2(lon * 4.0 + 0.3, b * 1.3 + 0.2), 1.0).g;
	float band = exp(-b * b / 0.030) * (0.35 + 1.1 * n1);
	band *= 1.0 - 0.75 * exp(-(b - 0.03) * (b - 0.03) / 0.0016) * smoothstep(0.35, 0.65, n2);
	col += vec3(0.80, 0.86, 1.0) * band * 0.020;
	return col;
}

// 달: 바다의 얼룩과 조금 이지러진 둘레
vec4 night_moon(vec3 d, float px, sampler2D noise) {
	vec3 m = sky_moon.xyz;
	float c = dot(d, m);
	if (c < 0.99) return vec4(0.0);
	vec3 r = normalize(cross(vec3(0.0, 1.0, 0.0), m));
	vec3 u = cross(m, r);
	const float R = 0.0118; // 겉보기 반지름(라디안). 실제 달의 2.6배로, 폰의 화면에서 얼룩이 보이는 크기다
	vec2 q = vec2(dot(d, r), dot(d, u)) / R;
	float l = length(q);
	float edge = smoothstep(1.0 + px / R, 1.0 - px / R, l);
	if (edge <= 0.0) return vec4(0.0);
	vec3 nrm = vec3(q, sqrt(max(1.0 - l * l, 0.0)));
	float lit = smoothstep(-0.06, 0.22, dot(nrm, normalize(vec3(0.62, -0.22, 0.75))));
	float sea = smoothstep(0.42, 0.60, textureLod(noise, q * 0.055 + vec2(0.31, 0.64), 2.0).r);
	vec3 col = mix(vec3(1.0, 0.97, 0.90), vec3(0.60, 0.61, 0.64), sea * 0.8) * mix(0.02, 1.0, lit) * (0.80 + 0.20 * nrm.z);
	return vec4(col, edge);
}

vec3 night_halo(vec3 d) {
	float c = max(dot(d, sky_moon.xyz), 0.0);
	return vec3(0.72, 0.82, 1.0) * (0.060 * pow(c, 1400.0) + 0.020 * pow(c, 120.0) + 0.006 * pow(c, 12.0));
}

vec3 aurora_band(vec3 d, float z0, float seed, float t, sampler2D noise) {
	float s = d.z * sign(z0);
	if (s < 0.03) return vec3(0.0);
	float w = abs(z0);
	float x = d.x / s * w; // 커튼을 따라간 자리
	float far = exp(-x * x * 0.018);
	float wig = (0.20 * sin(x * 0.85 + t * 0.045 + seed) + 0.11 * sin(x * 2.1 - t * 0.07 + seed * 2.3) + 0.045 * sin(x * 4.6 + t * 0.11 + seed * 4.1)) * far;
	float H = d.y * (w + wig * w * 1.6) / s; // 커튼의 아랫단이 1
	if (H < 0.9 || H > 3.6) return vec3(0.0);
	float ray = textureLod(noise, vec2(x * 0.052 + seed * 0.37 + t * 0.0011, 0.13 + H * 0.004 + t * 0.0007), 1.0).r;
	float fine = textureLod(noise, vec2(x * 0.21 + seed * 0.71 - t * 0.0016, 0.47 + H * 0.006), 1.0).g;
	float patchy = smoothstep(0.20, 0.75, textureLod(noise, vec2(x * 0.017 + seed * 0.19 - t * 0.0009, 0.81 + t * 0.0005), 3.0).r + 0.16 * sin(x * 0.5 - t * 0.05 + seed));
	float tall = 0.22 + 0.55 * ray; // 빛살마다 키가 다르다
	float up = max(H - 1.0, 0.0);
	float body = smoothstep(0.955, 1.06, H) * exp(-up / tall);
	float beam = 0.45 + 0.9 * smoothstep(0.30, 0.70, ray) * (0.6 + 0.8 * fine);
	vec3 col = mix(vec3(0.07, 1.0, 0.36), vec3(0.05, 0.62, 0.62), smoothstep(0.10, 0.55, up));
	col = mix(col, vec3(0.62, 0.20, 0.72), smoothstep(0.45, 1.20, up));
	return col * (body * beam * patchy * far);
}

vec3 night_aurora(vec3 d, float t, sampler2D noise) {
	if (d.y < 0.03) return vec3(0.0);
	return (aurora_band(d, 0.95, 1.7, t, noise) + 0.7 * aurora_band(d, 1.75, 4.2, t * 0.8, noise) + 0.8 * aurora_band(d, -0.75, 7.9, t * 1.1, noise))
			* smoothstep(0.03, 0.14, d.y);
}
