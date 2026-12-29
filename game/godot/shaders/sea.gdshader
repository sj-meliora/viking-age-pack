// 원해의 물 (#75, Claude가 정한 결정): sea.gd의 물결 열둘로 물의 면을 실제로 솟게 하고, 하늘빛을 비춘다.
// - 면의 기울기는 화소마다 같은 식에서 바로 얻는다. 그물의 칸이 커도 가까운 물결의 빛은 뭉개지지 않는다.
// - 화소보다 짧은 물결은 그리지 않고, 그 기울기의 몫을 거칠기로 옮긴다. 남겨 두면 먼 물이 지글거린다. 화소가 덮는 넓이는
//   보는 쪽으로 길고 옆으로 좁으므로, 물결의 방향마다 따로 셈한다.
// - 비스듬히 보면 나를 향한 물결의 면만 보인다. 그래서 먼 바다는 수평선의 밝은 하늘이 아니라 그보다 높은 하늘을 비춰 어둡다.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx, shadows_disabled; // 깊은 물에는 배의 그림자가 맺힐 바닥이 없다
#include "haze.gdshaderinc"

const int WAVES = 12;
uniform vec4 wave[WAVES]; // 파수 x, z, 위상, 진폭
uniform float crisp = 1.0;  // 마루가 뾰족한 정도. 1이면 물의 알갱이가 원을 그리는 실제의 물결이다
uniform sampler2D waves : repeat_enable, filter_linear_mipmap_anisotropic; // 잔물결의 기울기 (tools/make_waves.py)
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec3 deep : source_color = vec3(0.030, 0.105, 0.135);   // 물속에서 되돌아 나오는 빛
uniform vec3 thin : source_color = vec3(0.120, 0.420, 0.400);   // 햇빛이 비쳐 든 얇은 마루
uniform float thin_k = 0.55;
uniform float ripple_rms = 0.105; // 잔물결의 기울기
uniform float foam_from = 0.20;   // 마루가 이만큼 접히면 흰 물이 인다
uniform float foam_k = 0.80;
uniform float surf_k = 1.0;       // 바위에 부서지는 흰 물의 폭
global uniform float fsr_bias;
global uniform vec3 sun_dir;
// 배 (yard.gd)
uniform mat4 hull_inv;
uniform vec4 hull_dim = vec4(0.0); // 물선의 반길이, 반폭(m), 빠르기(m/s), 거품이 뒤로 흐른 거리(m)
uniform float hull_shade = 0.62;
uniform float hull_foam = 0.40;
// 선체의 모양: 물선의 반폭은 폭 × (1 - s^x)^y이고, 높이 h에서는 h·z - h²·w만큼 넓다. 처음 값은 낚싯배, 레이드 배는 raidship.gd가 넣는다.
// 실제 선체보다 넓게 자르면 물이 비어서, 뱃전 밑에 뒤의 하늘빛이 흰 줄로 보인다 (#64)
uniform vec4 hull_form = vec4(2.1, 1.0, 1.40, 3.0);
uniform vec2 hull_span = vec2(-0.30, 0.30); // 단면을 맞춘 높이의 범위 (m)
uniform float hull_line = 0.045;
// 항적 (wake.gd)
uniform sampler2D wake_tex : filter_linear, repeat_disable;
uniform vec4 wake_box = vec4(0.0);
uniform float wake_k = 2.2;
uniform float wake_foam = 0.55;

// 낚싯줄과 물고기가 물을 건드린 자리에서 퍼지는 고리 (fishing.gd). 항적의 그림은 화소가 7.5 cm라 잔 고리를 담지 못해서 식으로 그린다
uniform vec4 drop[8];    // 자리 x, z, 지난 시간(초), 세기
uniform int drops = 0;   // 고리의 수. 0이면 셈하지 않는다

// 궂은 날 (sea_weather.gd)
uniform float rain = 0.0; // 빗방울이 그리는 고리의 양 (0~1)
uniform float murk = 0.0; // 뒤집힌 물이 품은 잔거품: 물빛이 검푸른색에서 탁한 잿빛 초록이 된다 (0~1)
uniform float gale = 0.0; // 센 바람이 거품을 길게 끌어 놓은 정도 (0~1)
uniform float wild = 0.0; // 겨울의 큰 파도 (0~1): 흰 물이 더 희고 넓고, 솟은 마루에 하늘빛이 비쳐 든다
uniform vec2 blow = vec2(0.96, 0.28); // 바람이 가는 쪽 (단위 벡터)

uniform sampler2D land_map : repeat_disable, filter_linear_mipmap; // A: 물가에 가까운 정도 (60 m 밖은 0, 뭍은 1)
uniform vec4 land_rect = vec4(0.0, 0.0, 1.0, 1.0);

// 얕은 물 (#78, Claude가 정한 결정): 바닥의 실제 높이로 물의 깊이를 셈해서, 얕은 곳에서는 바닥의 모래와 해초가 비치고 깊어지며 청록을 거쳐 검푸르게 잠긴다.
// 물의 판은 불투명하게 둔다. 바닥을 이 셰이더가 직접 그리므로 투명한 판을 겹쳐 그리는 시간이 들지 않는다
uniform sampler2D floor_map : repeat_disable, filter_linear; // 바닥의 높이 (m)
uniform vec4 floor_rect = vec4(0.0);
uniform float shoal = 1.0;  // 얕은 물의 빛깔의 세기
uniform float bend = 0.12;  // 물결의 면이 바닥의 모습을 옮기는 정도. 실제만큼(0.5) 옮기면 폰의 낮은 해상도에서 바닥이 떨린다
uniform float net_k = 0.0;  // 빛그물의 세기 (sea.gd: 해가 나고 높을 때)

// 섬 가까이에서 큰 파도가 낮아지는 정도 (sea.gd의 calm()과 같은 셈)
uniform sampler2D calm_map : repeat_disable, filter_linear;
uniform vec4 calm_rect = vec4(0.0);
uniform float calm_k = 0.0;

varying vec2 x0;    // 물의 알갱이의 처음 자리
varying float rise; // 솟은 높이

float calm(vec2 p) {
	return calm_k > 0.0 ? mix(1.0, textureLod(calm_map, (p - calm_rect.xy) * calm_rect.zw, 0.0).r, calm_k) : 1.0;
}

void vertex() {
	x0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
	float cell = max(length(VERTEX.xz) * 0.030, 0.03);
	vec3 o = vec3(0.0);
	float low = calm(x0);
	for (int i = 0; i < WAVES; i++) {
		vec2 k = wave[i].xy;
		float kl = length(k);
		float len = TAU / kl;
		float a = low * wave[i].w * (1.0 - smoothstep(len * 0.14, len * 0.30, cell));
		float th = dot(k, x0) + wave[i].z;
		o.y += a * sin(th);
		o.xz += k / kl * (crisp * a * cos(th));
	}
	rise = o.y;
	VERTEX += o;
	NORMAL = vec3(0.0, 1.0, 0.0);
}

vec2 hash2(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	q += dot(q, q.yzx + 33.33);
	return fract((q.xx + q.yz) * q.zy);
}

// 빗방울이 떨어진 자리에서 퍼지는 고리의 기울기: 칸마다 한 방울이 떨어지고, 고리가 퍼지며 사라지면 칸 안의 다른 자리에 다시 떨어진다
vec2 drip(vec2 p, float cell, float rate, float px) {
	vec2 g = p / cell;
	vec2 id = floor(g);
	vec2 h0 = hash2(id + 17.0);
	float t = haze_time * rate * (0.75 + 0.5 * h0.x) + h0.y * 9.0;
	float age = fract(t);
	vec2 h = hash2(id + mod(floor(t), 311.0) * vec2(3.7, 1.9));
	if (h.x > 0.25 + 0.75 * rain) return vec2(0.0); // 약한 비에서는 빈 칸이 많다
	vec2 d = (g - id - 0.32 - 0.36 * h) * cell;
	float r = length(d), at = age * cell * 0.30, w = 0.010 + 0.012 * age;
	float q = (r - at) / w;
	return d / max(r, 1e-3) * (-q * exp(-q * q)) * (1.0 - age) * (1.0 - age) * (1.0 - smoothstep(w * 0.5, w * 1.6, px));
}

// 얕은 물에서 되돌아 나오는 빛. n은 큰 물결의 면, h는 물의 깊이 (m)
vec3 bottom(vec3 at, vec3 v, vec3 n, float h, vec3 open_sea, float gl, float gv, out float show) {
	vec3 t = refract(-v, n, 0.752);
	float down = max(-t.y, 0.30);
	vec2 f = at.xz + t.xz / down * h;
	h = mix(h, clamp(at.y - texture(floor_map, (f - floor_rect.xy) * floor_rect.zw).r, 0.0, 18.0), 0.6);
	f = at.xz + t.xz / down * h;
	float a = texture(noise_a, f * 0.0113).r, b = texture(noise_b, f * 0.047).r, c = texture(noise_b, f * 0.21 + 0.3).r;
	h = max(h + (b - 0.5) * 1.2 * smoothstep(0.3, 2.0, h), 0.0); // 높이 자료는 7 m 간격이라 잔 굴곡을 더한다
	// 흰 조가비 모래와 갈색 해초. 뭍에 붙은 얕은 바위에는 해초가 덮인다
	float weed = smoothstep(0.36, 0.52, a * 0.45 + b * 0.35 + c * 0.20 + 0.22 * smoothstep(2.2, 0.4, h));
	vec3 bed = mix(vec3(0.135, 0.128, 0.100), vec3(0.052, 0.050, 0.028), weed) * (0.72 + 0.56 * c);
	if (net_k > 0.01) { // 빛그물: 물결이 모은 빛이 바닥에 그리는 줄. 서로 다르게 흐르는 두 무늬의 값이 같아지는 곳만 밝다
		vec2 q = f + n.xz * h * 0.6;
		float s1 = texture(noise_b, q * 0.105 + vec2(haze_time * 0.0050, haze_time * 0.0030)).r;
		float s2 = texture(noise_b, mat2(vec2(0.62, 0.78), vec2(-0.78, 0.62)) * q * 0.132 - vec2(haze_time * 0.0045, -haze_time * 0.0040)).r;
		float d = abs(s1 - s2);
		float line = 1.0 - smoothstep(0.0, 0.16, d);
		float sharp_ = 1.0 - smoothstep(0.10, 0.45, max(gl, gv * 0.5)); // 줄이 화소보다 가늘어지면 거둔다. 남기면 지글거린다
		bed *= 1.0 + net_k * (line * line * 0.80 - 0.12) * sharp_ * smoothstep(0.15, 0.9, h) * (1.0 - smoothstep(3.5, 9.0, h));
	}
	vec3 pass = exp(-vec3(0.300, 0.074, 0.066) * (h / down + h)); // 내려갔다 올라오는 동안 붉은빛부터 물에 먹힌다
	vec3 mid = vec3(0.012, 0.047, 0.060); // 얕은 물이 품은 빛
	show = shoal * (1.0 - smoothstep(7.0, 17.0, h));
	return mix(open_sea, bed * pass + mid * (1.0 - pass.g), show);
}

float lattice(float net, float cover, float px) {
	float wide = 0.012 + 0.30 * cover * cover;
	float web = 1.0 - smoothstep(wide * 0.35, wide, net);
	return mix(web, cover * cover, smoothstep(0.25, 1.2, px)); // 그물의 줄이 화소보다 가늘면 덮인 몫으로 바꾼다
}

uniform float gleam = 1.0; // 비친 하늘의 밝기에 곱하는 값 (sea.gd): 노출을 크게 올린 흐린 밤에 물이 하늘보다 밝아지지 않게 한다
uniform float froth = 1.0; // 거품의 밝기에 곱하는 값 (sea.gd): 밤에는 거품이 홀로 빛나지 않게 낮춘다

void fragment() {
	vec3 wpos = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 to = CAMERA_POSITION_WORLD - wpos;
	float dist = length(to);
	vec3 v = to / dist;
	vec2 vh = normalize(v.xz + vec2(1e-5, 0.0));
	vec2 vs = vec2(-vh.y, vh.x);
	// 화소 하나가 덮는 물의 넓이 (m): 옆으로 gl, 보는 쪽으로 gv
	float gl = dist * 2.0 / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
	float gv = gl / max(v.y, 0.02);

	vec2 sl = vec2(0.0);
	float jxx = 0.0, jzz = 0.0, jxz = 0.0, lost = 0.0, past = 0.0;
	float low = calm(x0);
	for (int i = 0; i < WAVES; i++) {
		vec2 k = wave[i].xy;
		float kl = length(k);
		float a = low * wave[i].w;
		float step_px = abs(dot(k, vh)) * gv + abs(dot(k, vs)) * gl; // 화소 하나를 지날 때의 위상
		float w = 1.0 - smoothstep(0.8, 2.4, step_px);
		lost += 0.5 * a * a * kl * kl * (1.0 - w * w);
		if (w < 0.004) continue;
		float th = dot(k, x0) + wave[i].z;
		float sn = sin(th), cs = cos(th);
		float s = sn * a * w * crisp / kl;
		past += kl * a * w * (sn * 0.70 + cs * 0.71); // 마루가 조금 전에 지나간 자리
		sl += k * (a * w * cs);
		jxx += k.x * k.x * s;
		jzz += k.y * k.y * s;
		jxz += k.x * k.y * s;
	}
	if (gale > 0.0) { // 거친 바다: 물마루의 뒷면은 거의 스치듯 보인다. 화소가 덮는 길이를 그만큼 길게 잡지 않으면 잔무늬가 줄지어 어른거린다
		float tilt = (v.y - dot(sl, v.xz)) / sqrt(1.0 + dot(sl, sl));
		gv = mix(gv, max(gv, gl / max(tilt, 0.02)), gale);
	}
	// 잔물결: 바람이 스친 곳은 거칠고, 사이는 매끈하다
	vec2 p = wpos.xz;
	float gust = smoothstep(0.30, 0.72, texture(noise_a, p * 0.0016 + vec2(-haze_time * 0.0010, 0.0)).r * 0.65 + texture(noise_a, p * 0.0051 + vec2(-haze_time * 0.0022, 0.3)).r * 0.35);
	float rms = ripple_rms * mix(0.55, 1.35, gust);
	vec2 u1 = x0 / 5.3 + vec2(-haze_time * 0.115, haze_time * 0.018);
	mat2 r2 = mat2(vec2(0.83, 0.56), vec2(-0.56, 0.83));
	vec2 u2 = (r2 * x0) / 13.7 + vec2(-haze_time * 0.062, 0.31 - haze_time * 0.021);
	float sharp = exp2(fsr_bias); // 0.5배로 그릴 때 엔진이 더 고운 그림을 읽지 않게 되돌린다
	vec2 du = vh * gv * sharp, dv = vs * gl * sharp;
	vec2 n1 = (textureGrad(waves, u1, du / 5.3, dv / 5.3).rg * 2.0 - 1.0) * 4.0;
	vec2 n2 = transpose(r2) * ((textureGrad(waves, u2, r2 * du / 13.7, r2 * dv / 13.7).rg * 2.0 - 1.0) * 4.0);
	// 화소가 덮는 길이가 그림의 물결보다 길어지면 그 층을 거두고 거칠기로 옮긴다. 남겨 두면 보는 쪽으로 번진 줄이 해를 향해 모인다
	float k1 = 1.0 - smoothstep(0.12, 0.9, gv);
	float k2 = 1.0 - smoothstep(0.35, 2.6, gv);
	// 중간 거리의 물결: 같은 그림을 크게 펴서, 잔물결이 사라진 자리가 매끈한 판으로 보이지 않게 한다
	mat2 r3 = mat2(vec2(0.96, -0.28), vec2(0.28, 0.96));
	vec2 u3 = (r3 * x0) / 47.0 + vec2(-haze_time * 0.030, 0.63);
	vec2 u4 = x0 / 171.0 + vec2(0.17 - haze_time * 0.012, 0.29);
	vec2 n3 = transpose(r3) * ((textureGrad(waves, u3, r3 * du / 47.0, r3 * dv / 47.0).rg * 2.0 - 1.0) * 4.0);
	vec2 n4 = (textureGrad(waves, u4, du / 171.0, dv / 171.0).rg * 2.0 - 1.0) * 4.0;
	float k3 = smoothstep(0.10, 0.8, gv) * (1.0 - smoothstep(1.2, 9.0, gv));
	float k4 = smoothstep(0.6, 4.0, gv) * (1.0 - smoothstep(5.0, 34.0, gv));
	sl += (n1 * 0.62 * k1 + n2 * 0.78 * k2 + n3 * 0.60 * k3 + n4 * 0.50 * k4) * rms;
	lost += rms * rms * (1.0 - 0.40 * k1 * k1 - 0.55 * k2 * k2);

	// 배의 항적
	vec3 wake = vec3(0.0);
	if (wake_box.w > 0.5) {
		vec2 wu = (p - wake_box.xy) * wake_box.z;
		vec2 we2 = smoothstep(vec2(0.5), vec2(0.44), abs(wu));
		float we = we2.x * we2.y;
		if (we > 0.0) {
			float wd = max(0.075, gl);
			vec2 h = vec2(wd * wake_box.z, 0.0);
			wu += 0.5;
			wake = texture(wake_tex, wu).rgb * we;
			sl += vec2(texture(wake_tex, wu + h.xy).r - texture(wake_tex, wu - h.xy).r, texture(wake_tex, wu + h.yx).r - texture(wake_tex, wu - h.yx).r)
				* 0.1 / (2.0 * wd) * we * wake_k;
		}
	}

	if (drops > 0 && distance(p, drop[0].xy) < 5.0) {
		for (int i = 0; i < drops; i++) {
			vec2 to_d = p - drop[i].xy;
			float dr = length(to_d), age = drop[i].z;
			float wl = 0.13 + 0.07 * age;              // 물결의 길이: 긴 물결이 먼저 달아나서 고리는 갈수록 성글다
			float off = dr - 0.03 - 0.34 * age;        // 고리의 앞머리에서 잰 거리
			float wide = 0.07 + 0.11 * age;
			float k = drop[i].w * exp(-age / 0.95) / (1.0 + dr * 1.1) * exp(-off * off / (wide * wide));
			k *= 1.0 - smoothstep(0.22, 0.5, gl / wl); // 화소보다 잔 고리는 그리지 않는다
			sl += to_d / max(dr, 0.02) * cos(off / wl * 6.2832) * k * 0.34;
		}
	}

	// 비: 가까이에는 방울마다 고리가 퍼지고, 고리가 화소보다 가늘어지는 데부터는 물의 면이 거칠어진 것으로만 보인다
	if (rain > 0.01) {
		float near = max(gl, gv * 0.35);
		if (near < 0.03) sl += (drip(x0, 0.31, 2.3, near) + drip(x0 * mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80)) + 5.0, 0.19, 2.9, near)) * 0.85;
		lost += 0.010 * rain * smoothstep(0.004, 0.03, near);
	}

	// 비스듬히 보면 나를 향한 면만 보인다: 그리지 않은 물결의 기울기 가운데 보이는 몫의 평균
	float sg = sqrt(lost);
	float lean = lost / (max(v.y, 0.0) / max(length(v.xz), 0.05) + 0.8 * sg + 1e-4);
	vec3 tx = vec3(1.0 - jxx, sl.x, -jxz);
	vec3 tz = vec3(-jxz, sl.y, 1.0 - jzz);
	vec3 n = normalize(cross(tz, tx));
	n = normalize(n + vec3(vh.x, 0.0, vh.y) * lean);
	// 비친 방향이 물 밑으로 가지 않게 한다: 물결의 뒷면은 다음 물결의 하늘빛을 비춘다
	n = normalize(n + v * max(0.04 - dot(n, v), 0.0)); // 등진 면은 돌려세운다
	vec3 r = reflect(-v, n);
	r.y = 0.05 + 0.5 * (r.y + sqrt(r.y * r.y + 0.012)); // 0 밑으로는 가지 않는 매끈한 최댓값. 밑으로 가면 땅의 어두운 빛이 검은 줄로 비친다
	n = normalize(v + normalize(r));
	float nv = clamp(dot(n, v), 0.0, 1.0);
	float fres = 0.02 + 0.98 * pow(1.0 - nv, 5.0);

	// 흰 물: 마루가 접히는 곳
	float fold = 1.0 - (1.0 - jxx) * (1.0 - jzz) + jxz * jxz;
	float lace = texture(noise_b, x0 * 0.115, fsr_bias).r * 0.55 + texture(noise_b, x0 * 0.37 + 0.4, fsr_bias).r * 0.45;
	// 부서지는 마루는 부드러운 흰 물이고, 마루가 지나간 자리에는 가는 거품의 그물이 옅게 남는다. 문턱 하나로 끊으면 물에 뜬 흰 점처럼 보인다
	float windy = 0.45 + 0.55 * gust;
	float from = mix(foam_from, 0.09, gale), wide = mix(0.34, 0.20, gale); // 센 바람에서는 덜 접힌 마루도 부서진다
	float brk = smoothstep(from - 0.06, from + wide, fold + (lace - 0.5) * 0.16) * windy;
	float crest = smoothstep(from - 0.10, from + 0.36, past + (lace - 0.5) * 0.22) * windy;
	float land = texture(land_map, (p - land_rect.xy) * land_rect.zw).a;
	float net = 0.0;
	if (max(crest, brk) > 0.02 || land > 0.72) { // 거품이 있는 곳에서만 읽는다
		float lod = log2(max(sqrt(gl * gv) * sharp, 1e-3) * 512.0);
		net = abs(textureLod(noise_b, x0 * 0.105 + 0.2, max(lod - 3.25, 0.0)).r - 0.5) * 0.55 + abs(textureLod(noise_b, x0 * 0.31 + vec2(0.7, haze_time * 0.006), max(lod - 1.69, 0.0)).r - 0.5) * 0.45;
	}
	float curd = smoothstep(0.62 - 0.55 * brk, 1.02 - 0.55 * brk, lace + (0.5 - net * 2.0) * 0.35);
	float foam = max(brk * curd, lattice(net, crest * 0.8, gl) * smoothstep(0.03, 0.40, crest) * mix(0.42, 0.60, wild)) * mix(foam_k, 0.95, wild);
	if (gale > 0.01) { // 센 바람은 거품을 바람 쪽으로 길게 끌어 줄을 긋는다
		vec2 a = vec2(dot(x0, blow), dot(x0, vec2(-blow.y, blow.x)));
		vec2 ax = vec2(abs(dot(vh, blow)) * gv + abs(dot(vs, blow)) * gl, abs(dot(vh, vec2(-blow.y, blow.x))) * gv + abs(dot(vs, vec2(-blow.y, blow.x))) * gl) * sharp;
		a.y += 1.1 * sin(a.x * 0.071) + 0.5 * sin(a.x * 0.19 + 1.0); // 곧은 자로 그은 줄이 되지 않게 굽힌다
		vec2 s1 = vec2(0.016, 0.21), s2 = vec2(0.0052, 0.052);
		float l1 = textureGrad(noise_b, a * s1 + vec2(-haze_time * 0.012, 0.0), vec2(ax.x * s1.x, 0.0), vec2(0.0, ax.y * s1.y)).r;
		float l2 = textureGrad(noise_b, a * s2 + vec2(-haze_time * 0.004, 0.37), vec2(ax.x * s2.x, 0.0), vec2(0.0, ax.y * s2.y)).r;
		float thin_ = 1.0 - smoothstep(0.5, 3.0, ax.y); // 줄이 화소보다 가늘어지면 넓은 줄만 남긴다
		float line = smoothstep(0.62, 0.84, l1) * thin_ * 0.70 + smoothstep(0.56, 0.80, l2) * (0.30 + 0.70 * smoothstep(0.40, 0.66, l1)) * 0.55;
		// 가까이에서는 잔거품이 드문드문 이어진 줄이다. 이어 칠하면 붓 자국처럼 보인다
		float torn = mix(smoothstep(0.42, 0.72, texture(noise_b, a * vec2(0.23, 0.61) + 0.13, fsr_bias).r * 0.55 + lace * 0.45), 0.42, smoothstep(0.02, 0.12, gl));
		foam = max(foam, line * gale * (0.30 + 0.70 * gust) * 0.80 * torn);
	}
	if (wake.g > 0.004) {
		// 그림을 서로 다른 각으로 돌리고, 서로 나누어떨어지지 않는 크기로 겹친다. 같은 방향으로 겹치면 레이드 배의 넓은 자취에 바둑판이 보인다
		float churn = texture(noise_b, mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80)) * p * 0.113).r * 0.34 + texture(noise_b, mat2(vec2(0.31, 0.95), vec2(-0.95, 0.31)) * p * 0.29 + 0.3).r * 0.36
			+ texture(noise_b, mat2(vec2(-0.54, 0.84), vec2(-0.84, -0.54)) * p * 0.71 + 0.6).r * 0.30;
		foam = max(foam, clamp(wake.g, 0.0, 1.0) * mix(wake_foam, 0.95, wild) * smoothstep(0.30, 0.68, churn + wake.g * 0.25));
	}

	// 바위에 부딪는 흰 물: 너울을 맞는 쪽에서 마루가 닿을 때마다 부서지고, 물러난 자리에는 거품이 그물처럼 남아 흩어진다
	vec2 lu = (p - land_rect.xy) * land_rect.zw;
	if (land > 0.72) {
		float gap = (1.0 - land) * 60.0; // 물가까지의 거리 (m)
		vec2 e = 9.0 * land_rect.zw;
		vec2 in_land = vec2(texture(land_map, lu + vec2(e.x, 0.0)).a - texture(land_map, lu - vec2(e.x, 0.0)).a, texture(land_map, lu + vec2(0.0, e.y)).a - texture(land_map, lu - vec2(0.0, e.y)).a);
		float face = 0.30 + 0.70 * smoothstep(-0.3, 0.7, dot(in_land, normalize(wave[0].xy)) / (length(in_land) + 0.02));
		float hit = smoothstep(-0.15, 0.40, rise);
		float reach = (0.8 + 3.2 * hit * face) * surf_k;
		float fill = 1.0 - smoothstep(reach * 0.5, reach + 0.4, gap + (lace - 0.5) * 2.4);
		float rest = (1.0 - smoothstep(reach, reach + 9.0 * face, gap)) * 0.50;
		float cover = max(fill, rest);
		foam = max(foam, lattice(net, cover, gl) * smoothstep(0.0, 0.25, cover) * mix(0.50, 0.62 + 0.36 * lace, fill));
	}

	// 배의 물선 (water.gdshader와 같은 식): 배 안의 물은 그리지 않는다
	float hull_ao = 0.0;
	if (hull_dim.x > 0.0) {
		vec3 q = (hull_inv * vec4(wpos, 1.0)).xyz;
		vec2 hq = abs(q.xz);
		if (hq.x < hull_dim.y + 1.2 && hq.y < hull_dim.x + 1.2) {
			float sunk = clamp(q.y, hull_span.x, hull_span.y); // 이 자리의 배가 잠긴 깊이
			float hs = clamp(hq.y / hull_dim.x, 0.0, 0.995);
			float hb = 1.0 - pow(hs, hull_form.x);
			float hk = hull_dim.y / hull_dim.x * hull_form.x * hull_form.y * pow(hs, hull_form.x - 1.0) * pow(hb, hull_form.y - 1.0);
			float he = max((hq.x - hull_dim.y * pow(hb, hull_form.y)) / sqrt(1.0 + hk * hk), hq.y - hull_dim.x) - sunk * (hull_form.z - sunk * hull_form.w);
			float under = max(hull_span.x - 0.04 - q.y, 0.0); // 큰 파도에서 고물이나 이물이 물 밖으로 들리면, 그 밑의 물은 배 안이 아니므로 지우지 않는다
			he = under > 0.0 ? max(he, 0.0) + under : he;
			if (he < -0.06) discard;
			hull_ao = exp(-max(he, 0.0) / 0.20) * hull_shade;
			float run = clamp(hull_dim.z / 2.0, 0.0, 1.0);
			float bow = smoothstep(-0.6, 1.0, q.z / hull_dim.x);
			vec2 bq = vec2(q.x, q.z + hull_dim.w);
			float bw = texture(noise_b, bq * 0.45).r;
			float bit = texture(noise_b, bq * 1.2 + 0.37).r * 0.65 + bw * 0.45;
			float hw = hull_line * (0.35 + 1.5 * bw) * mix(1.0, 1.0 + 1.6 * bow, run) * (1.0 + 3.0 * wild * (0.4 + 0.6 * bow)); // 큰 파도에서는 배의 둘레가 하얗게 끓는다
			foam = max(foam, (1.0 - smoothstep(hw * 0.15, hw, he)) * smoothstep(0.36, 0.86, bit) * mix(hull_foam, 0.92, wild) * mix(0.25, 0.45 + 0.55 * bow, run));
		}
	}

	// 얇은 마루: 해를 마주 볼 때, 솟은 물의 나를 향한 면으로 햇빛이 비쳐 나온다
	float back = pow(clamp(dot(-v, normalize(vec3(sun_dir.x, 0.12, sun_dir.z))), 0.0, 1.0), 3.0);
	float glow = thin_k * clamp(rise * 0.9 + 0.35, 0.0, 1.4) * (0.25 + 0.75 * back) * clamp(dot(sl, -vh) * 2.2 + 0.25, 0.0, 1.0);
	// 큰 파도의 솟은 마루는 얇아서, 구름 낀 날에도 뒤의 하늘빛이 비쳐 청록으로 밝다. 골은 두꺼워서 어둡다
	float tip = smoothstep(0.15, 1.05, rise / max(wave[0].w * 1.15, 0.05)) * wild;
	float steep = clamp(dot(sl, -vh) * 1.9 + 0.30, 0.0, 1.0);
	glow = mix(glow, tip * steep * (0.80 + 0.20 * back), wild);
	vec3 body = mix(mix(deep, vec3(0.075, 0.120, 0.122), murk), mix(thin, vec3(0.115, 0.335, 0.325), wild), clamp(glow, 0.0, 1.0) * mix(0.6, 0.85, wild));

	if (floor_rect.z > 0.0 && dist < 1400.0) {
		vec2 fu = (p - floor_rect.xy) * floor_rect.zw;
		vec2 fe = smoothstep(vec2(0.0), vec2(0.03), fu) * smoothstep(vec2(1.0), vec2(0.97), fu);
		float h = fe.x * fe.y > 0.0 ? wpos.y - texture(floor_map, fu).r : 99.0;
		if (h < 18.0) {
			float show;
			vec3 low = bottom(wpos, v, normalize(vec3(-sl.x * bend, 1.0, -sl.y * bend)), max(h, 0.0), body, gl, gv, show);
			body = mix(body, low, fe.x * fe.y * (1.0 - 0.75 * murk));
		}
	}
	ALBEDO = mix(body * (1.0 - fres), mix(vec3(0.70, 0.74, 0.76), vec3(0.88, 0.92, 0.94), wild) * froth, foam) * (1.0 - hull_ao * (1.0 - foam * 0.7));
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ROUGHNESS = mix(clamp(sqrt(1.42 * sg * 0.75 + 0.0036), 0.10, 0.62), 0.9, foam);
	SPECULAR = mix(0.26, 0.1, foam) * (1.0 - hull_ao * 0.8) * sqrt(gleam); // 엔진의 되비침은 SPECULAR의 제곱을 따른다
	METALLIC = 0.0;
	float hz = sea_haze(wpos, CAMERA_POSITION_WORLD);
	ALBEDO *= 1.0 - hz;
	SPECULAR *= 1.0 - hz;
	EMISSION = haze_rgb(wpos, CAMERA_POSITION_WORLD, 1.0) * hz;
}
