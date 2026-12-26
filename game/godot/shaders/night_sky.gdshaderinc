// 밤하늘: 별, 은하수, 달, 오로라 (#41, Claude가 정한 결정). sky.gdshader가 눈에 보이는 하늘에만 더한다.
// - 별은 실제 목록의 6등급까지 5,044개다. 그래서 계절마다 그 계절의 별자리가 뜬다. 자리는 tools/make_night_sky.py가 구운
//   stars.png(면 여섯, 칸마다 별 하나)에서 읽고, 화면의 화소 하나보다 작아지지 않게 그린다. 화소보다 작으면 카메라를 돌릴 때마다
//   켜졌다 꺼진다.
// - 은하수는 Gaia의 그림(milkyway.png), 달의 무늬는 NASA의 달 지도(moon.png)다. 출처와 사용 조건은 assets/sky/README.md에 있다.
// - 하늘은 북극(높이각 61.5도)을 축으로 항성시에 따라 돈다. 항성시는 Daylight.sidereal이 계절과 시각에서 구한다.
// - 오로라는 피요르드와 나란한 동서 방향의 커튼이다. 커튼의 아랫단과 높이를 방향에서 바로 셈하므로, 여러 겹을 겹쳐 읽는 방법처럼
//   층이 보이거나 무겁지 않다.
global uniform vec4 sky_moon;  // xyz: 달이 있는 쪽, w: 달의 밝기
global uniform vec4 sky_night; // x: 별의 밝기, y: 항성시(라디안), z: 오로라의 세기, w: 맑은 밤에 구름을 걷는 정도
uniform sampler2D star_tex : filter_nearest, repeat_disable;
uniform sampler2D mw_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D moon_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float star_gain = 1.0;
uniform float mw_gain = 1.0;
uniform float moon_r = 0.022; // 달의 겉보기 반지름(라디안). 실제 달의 다섯 배로, 폰의 화면에서 바다의 무늬가 보이는 크기다

const vec3 POLE = vec3(0.0, 0.8788, -0.4772);     // 북위 61.5도의 하늘의 북극
const vec3 MERIDIAN = vec3(0.0, 0.4772, 0.8788);  // 적도가 자오선과 만나는 자리 (남쪽 높이각 28.5도)
// 845년의 적도 좌표를 은하 좌표로 (tools/make_night_sky.py가 셈한 값)
const vec3 GAL0 = vec3(-0.3283030, -0.8238139, -0.4621124);
const vec3 GAL1 = vec3(0.4447005, -0.5664221, 0.6938353);
const vec3 GAL2 = vec3(-0.8333418, 0.0222867, 0.5523085);

vec4 night_hash(vec3 p) {
	vec4 q = fract(vec4(p.xyzx) * vec4(0.1031, 0.1030, 0.0973, 0.1099));
	q += dot(q, q.wzxy + 33.33);
	return fract((q.xxyz + q.yzzw) * q.zywx);
}

// 방향을 정육면체의 면과 그 속의 자리(-1~1)로. tools/make_night_sky.py의 faces와 같다
vec3 night_face(vec3 p) {
	vec3 a = abs(p);
	if (a.z >= a.x && a.z >= a.y) return vec3(p.xy / a.z, p.z > 0.0 ? 0.0 : 1.0);
	if (a.y >= a.x) return vec3(p.xz / a.y, p.y > 0.0 ? 2.0 : 3.0);
	return vec3(p.yz / a.x, p.x > 0.0 ? 4.0 : 5.0);
}

vec3 night_unface(vec2 s, float f) {
	return normalize(f < 1.5 ? vec3(s, f < 0.5 ? 1.0 : -1.0) : (f < 3.5 ? vec3(s.x, f < 2.5 ? 1.0 : -1.0, s.y) : vec3(f < 4.5 ? 1.0 : -1.0, s)));
}

// 맨눈에 하나하나 보이지 않는 별: 은하수가 밝은 자리에만 고운 알갱이로 뿌린다
float star_dust(vec3 p, vec3 q, float n, float px) {
	vec2 c = floor((q.xy * 0.5 + 0.5) * n);
	vec4 h = night_hash(vec3(c, q.z * 17.0 + 11.0));
	float r = length(p - night_unface(((c + 0.2 + 0.6 * h.xy) / n) * 2.0 - 1.0, q.z)) / (px * 0.80);
	return h.z * h.z * h.z * exp(-r * r);
}

const float STAR_N = 128.0; // 면 하나의 칸

vec3 night_stars(vec3 d, float px) {
	float c = cos(sky_night.y);
	float s = sin(sky_night.y);
	float m = dot(d, MERIDIAN);
	vec3 p = vec3(c * m - s * d.x, s * m + c * d.x, dot(d, POLE)); // 845년의 적도 좌표 (x: 적경 0도, z: 북극)
	vec3 q = night_face(p);
	vec2 t = (q.xy * 0.5 + 0.5) * STAR_N + 1.0; // 면의 둘레에 옆 면의 칸이 한 줄씩 더 있다
	ivec2 b = ivec2(floor(t - 0.5));
	vec3 col = vec3(0.0);
	for (int i = 0; i < 4; i++) {
		ivec2 k = b + ivec2(i & 1, i >> 1);
		vec4 e = texelFetch(star_tex, ivec2(k.x + int(q.z) * int(STAR_N + 2.0), k.y), 0);
		if (e.b <= 0.0) continue;
		float mag = 6.4 - e.b * 7.9;
		float f = pow(10.0, -0.4 * 0.72 * mag); // 화면의 밝기 폭이 눈보다 좁아서, 등급의 차이를 0.72배로 줄인다
		vec3 o = night_unface(((vec2(k) - 1.0 + e.rg) / STAR_N) * 2.0 - 1.0, q.z);
		float r = length(p - o) / (px * (0.74 + 1.05 * smoothstep(3.6, -0.6, mag)));
		float bv = e.a * 2.4 - 0.4;
		vec3 tint = mix(vec3(0.70, 0.82, 1.0), vec3(1.0, 0.97, 0.93), smoothstep(-0.2, 0.6, bv));
		tint = mix(tint, vec3(1.0, 0.74, 0.48), smoothstep(0.6, 1.8, bv));
		col += tint * (1.75 * f * exp(-r * r));
	}
	col *= star_gain;
	// 은하수
	vec3 g = vec3(dot(GAL0, p), dot(GAL1, p), dot(GAL2, p));
	float lat = asin(clamp(g.z, -1.0, 1.0)) / 0.5585054; // 은위 32도가 1
	if (abs(lat) < 1.0) {
		vec2 uv = vec2(0.5 - atan(g.y, g.x) / 6.2831853, 0.5 - 0.5 * lat);
		vec3 w = textureLod(mw_tex, uv, max(log2(px / 0.0015340), 0.0)).rgb * (1.0 - smoothstep(0.75, 1.0, abs(lat)));
		col += (w * 0.050 + w * star_dust(p, q, 200.0, px) * 0.07) * mw_gain;
	}
	return col;
}

// 달: 지구에서 본 앞면의 무늬. 보름에서 며칠 모자라서 왼쪽 둘레가 이지러졌다. 무늬의 위쪽은 하늘의 북극을 향하므로,
// 동쪽에서 뜰 때에는 왼쪽으로 기울고 남쪽에서 바로 선다
vec4 night_moon(vec3 d, float px) {
	vec3 m = sky_moon.xyz;
	if (dot(d, m) < 0.99) return vec4(0.0);
	vec3 r = normalize(cross(m, POLE));
	vec3 u = cross(r, m);
	vec2 q = vec2(dot(d, r), dot(d, u)) / moon_r;
	float l = length(q);
	float edge = smoothstep(1.0 + px / moon_r, 1.0 - px / moon_r, l);
	if (edge <= 0.0) return vec4(0.0);
	vec3 nrm = vec3(q, sqrt(max(1.0 - l * l, 0.0)));
	float lit = smoothstep(-0.05, 0.20, dot(nrm, normalize(vec3(0.50, -0.08, 0.86))));
	vec3 col = textureLod(moon_tex, vec2(0.5 + 0.5 * q.x, 0.5 - 0.5 * q.y), max(log2(px * 128.0 / moon_r), 0.0)).rgb;
	// 바다(어두운 무늬)가 하늘빛과 섞여 푸르게 보이면 달이 아니라 지구처럼 보인다. 바다도 하늘보다 뚜렷이 밝은 잿빛이 되게 무늬의 대비를 누른다
	float g = dot(col, vec3(0.3333));
	col = mix(vec3(g), col, 0.5) / max(g, 1e-3) * (0.40 * pow(g, 0.45) + 0.60 * g) * vec3(1.03, 1.0, 0.94);
	return vec4(col * mix(0.02, 1.0, lit) * (0.88 + 0.12 * nrm.z), edge);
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
