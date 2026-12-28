// 하늘: 높이각으로 섞는 하늘의 색, 해와 그 둘레의 빛, 천천히 흘러가는 뭉게구름.
// - 구름은 땅 위 cloud_height(m)에 펼친 평면에 구름 텍스처(assets/sky/clouds.png, tools/make_clouds.py)를 깔고,
//   카메라에서 그 평면까지 쏜 선이 닿는 자리를 읽는다. 그래서 구름이 원근에 맞게 지평선으로 갈수록 작아진다.
//   R 채널에서 문턱값을 잘라 구름을 만들고(cloud_cover가 덮는 정도), G 채널로 가장자리를 갉는다.
// - 구름의 그늘은 흐린 밉맵에서 읽은 두께와, 해 쪽으로 조금 옮긴 자리의 두께의 차이로 흉내 낸다. 해 쪽이 더 두꺼우면
//   그 구름은 그늘이다. 고운 밉맵에서 읽으면 구름 속에 잿빛 얼룩이 박혀서 흐린 밉맵에서 읽는다 (#29).
// - 땅과 집을 비추는 하늘의 빛(큐브맵, AT_CUBEMAP_PASS)에는 구름을 멈춘 채로 그리고 해의 원반은 그리지 않는다.
//   구름이 흘러가는 시간(cloud_time)은 전역 값이라서 바뀌어도 큐브맵을 다시 굽지 않는다. 눈에 보이는 하늘만 움직인다.
// (Claude가 정한 결정, game/README.md)
shader_type sky;
render_mode use_debanding;

global uniform float cloud_time;
global uniform vec3 sky_eye;      // 카메라의 자리. 엔진의 값(POSITION)을 읽으면 큐브맵을 프레임마다 다시 굽는다 (haze.gdshaderinc의 haze_time)
#include "res://shaders/review_mask.gdshaderinc"

// 시각에 따라 바뀌는 값은 전역 값이다 (#37). 전역 값은 바뀌어도 큐브맵을 다시 굽지 않으므로, 눈에 보이는 하늘은 프레임마다
// 부드럽게 바꾸고, 땅을 비추는 큐브맵은 world.gd가 bake를 바꿀 때(시각이 흐르면 1초 남짓마다)만 다시 굽는다. 색은 선형 값이다.
global uniform vec3 sky_sun;      // 해가 있는 쪽 (단위 벡터). 밤에는 땅 밑에 있다
global uniform vec3 sky_zenith;
global uniform vec3 sky_horizon;
global uniform vec3 sky_ground_h;
global uniform vec3 sky_ground_b;
#include "res://shaders/haze.gdshaderinc"
global uniform vec3 sky_sun_col;
global uniform vec3 sky_cloud_lit;
global uniform vec3 sky_cloud_shade;
global uniform vec3 sky_dusk;     // 노을: 해가 있는 쪽의 지평선에만 더하는 빛
global uniform vec3 sky_under;    // 낮은 해가 밑에서 비춘 구름의 밑면 (#39)
global uniform vec4 sky_veil;     // 비구름과 눈보라가 덮은 낮은 하늘 (sea_weather.gd). rgb: 공기의 빛, a: 물높이에서 1 m마다 가리는 정도 (0이면 없음)
global uniform vec4 sky_belt;     // rgb: 해를 등진 하늘의 분홍 띠, a: 그 밑에 차오르는 푸른 그늘 (#39)
global uniform vec4 sky_misc;     // x: 해 둘레의 빛, y: 눈에 보이는 하늘의 밝기(큐브맵은 1), z: 해의 원반의 밝기, w: 땅을 비추는 하늘빛의 비율
#include "res://shaders/night_sky.gdshaderinc"
uniform float bake = 0.0;         // 큐브맵을 다시 굽게 하는 값. 그림에는 쓰지 않는다
uniform float horizon_power = 3.0; // 클수록 지평선의 옅은 띠가 좁다
uniform float sun_disc = 0.99996; // 해의 원반의 크기(코사인)
uniform sampler2D cloud_tex : filter_linear_mipmap, repeat_enable;
uniform float cloud_cover = 0.45;
uniform float cloud_soft = 0.12;
uniform float cloud_scale = 9000.0; // 텍스처 한 장이 덮는 넓이(m)
uniform float cloud_height = 2200.0;
uniform float cloud_opacity = 1.0;
uniform vec2 cloud_wind = vec2(9.0, 3.0); // 구름이 흘러가는 빠르기(m/s)
uniform float sky_light = 1.0; // 땅과 집을 비추는 하늘빛의 세기. 보이는 하늘의 밝기는 그대로 두고 그늘과 풀밭만 밝힌다 (#29, Claude가 정한 결정)

uniform float cloud_v2 = 1.0;   // 시험용: 0이면 옛 구름(빛과 가장자리)으로 그린다
uniform float cloud_edge = 0.07; // 구름의 가장자리를 갉는 잔 노이즈의 세기

float cloud_n(vec2 uv) {
	vec4 c = texture(cloud_tex, uv);
	vec4 d = texture(cloud_tex, uv * 3.3 + vec2(0.37, 0.71));
	return c.r - (d.g - 0.5) * 0.12;
}

// 가장자리만 더 잘게 갉는다: 구름의 속은 그대로 두고, 문턱값 둘레에서만 작은 노이즈를 한 번 더 뺀다
float cloud_n2(vec2 uv, float th) {
	float n = cloud_n(uv);
	float e = texture(cloud_tex, uv * 9.7 + vec2(0.13, 0.57)).g - 0.5;
	float rim = 1.0 - smoothstep(0.0, 0.16, abs(n - th));
	return n - e * cloud_edge * rim;
}

// 두께가 있는 구름 (#29, Claude가 정한 결정): 밑면(cloud_height)에서 꼭대기까지 여러 층을 가까운 것부터 겹쳐 읽는다.
// 위로 갈수록 문턱값을 올려서, 밑은 평평하고 두꺼운 속만 솟는다. 밑면은 잿빛, 솟은 꼭대기와 해 쪽의 옆은 밝다.
uniform float cloud_vol = 1.0;        // 0이면 평평한 구름으로 그린다
uniform float cloud_thick = 350.0;    // 밑면에서 꼭대기까지(m)
uniform float cloud_rise = 0.22;      // 꼭대기에서 문턱값이 오르는 만큼
uniform float cloud_run = 450.0;      // 층이 옆으로 벌어지는 거리의 끝(m)
uniform float cloud_comb = 0.7;       // 층마다 읽는 그림을 층 사이 간격의 이만큼으로 흐린다. 0이면 옛 방식
uniform int cloud_steps = 8;          // 층의 수 (낮은 화질에서는 5)

// 구름에 비치는 노을: 해가 4도 넘게 지면 식고, 15도에서 꺼진다. 전에는 한밤에도 해 쪽의 구름이 붉었고, 물에 비친 하늘은 더 붉었다
float afterglow() {
	return smoothstep(-0.26, -0.07, sky_sun.y);
}

vec4 cloud_volume(vec3 d, vec3 pos, vec3 sky_col, float sd) {
	float th = 1.0 - cloud_cover + sky_night.w;
	vec2 sun2 = normalize(sky_sun.xz + vec2(1e-4)) * (420.0 / cloud_scale);
	vec2 drift = cloud_wind * cloud_time;
	// 수평선 가까이에서는 층 사이가 옆으로 크게 벌어져 계단이 보이므로 두께를 줄인다
	float tk = min(cloud_thick, cloud_run * d.y);
	// 층을 여덟 장만 겹치므로, 층 사이의 간격보다 잔 무늬를 층마다 읽으면 그 무늬가 층의 수만큼 되풀이되어
	// 구름의 가장자리가 빗살처럼 보였다. 층마다 읽는 그림은 간격만큼 흐리게 하고, 잔 무늬는 밑면에서 한 번만 읽어
	// 모든 층에 같이 뺀다 (#29, Claude가 정한 결정).
	float t0 = 2.0 * (cloud_height - pos.y) / (d.y + sqrt(d.y * d.y + 0.005));
	vec2 uv0 = (pos.xz + d.xz * t0 - drift) / cloud_scale;
	float gap = length(d.xz) * 2.0 * tk / float(cloud_steps) / (d.y + sqrt(d.y * d.y + 0.005)) / cloud_scale;
	float texels = float(textureSize(cloud_tex, 0).x);
	float lod = max(log2(max(gap * texels * cloud_comb, 1.0)), log2(max(t0 / cloud_scale * texels * 0.0016 / max(d.y, 0.05), 1.0)));
	float fine = (texture(cloud_tex, uv0 * 5.1 + vec2(0.37, 0.71)).g - 0.5) * 0.6 + (texture(cloud_tex, uv0 * 11.3 + vec2(0.13, 0.57)).g - 0.5) * 0.4;
	float saz = 0.5 + 0.5 * dot(normalize(d.xz + vec2(1e-5)), normalize(sky_sun.xz + vec2(1e-5)));
	vec3 acc = vec3(0.0);
	float left = 1.0;
	for (int i = 0; i < cloud_steps; i++) {
		float h = (float(i) + 0.5) / float(cloud_steps);
		float H = cloud_height + tk * h;
		float t = 2.0 * (H - pos.y) / (d.y + sqrt(d.y * d.y + 0.005));
		vec2 uv = (pos.xz + d.xz * t - drift) / cloud_scale;
		vec4 c = cloud_comb > 0.0 ? textureLod(cloud_tex, uv, lod) : texture(cloud_tex, uv);
		float e = cloud_comb > 0.0 ? fine : texture(cloud_tex, uv * 5.1 + vec2(0.37, 0.71)).g - 0.5;
		float n = c.r - e * (0.10 + 0.10 * h);
		float a = smoothstep(0.0, cloud_soft * 1.6, n - th - cloud_rise * h) * 0.55;
		a = 1.0 - pow(1.0 - a, 8.0 / float(cloud_steps));
		if (a < 0.003) continue;
		float ns = texture(cloud_tex, uv + sun2, 1.0).r; // 해 쪽이 더 두꺼우면 그늘
		float side = clamp((c.r - ns) * 3.5, -0.5, 0.5);
		float core = clamp((c.r - th) * 3.2, 0.0, 1.0);
		float l = clamp(mix(0.50 - 0.50 * core, 1.0, smoothstep(0.05, 0.85, h)) + side * 0.7, 0.0, 1.0);
		vec3 cc = mix(sky_cloud_shade, sky_cloud_lit, l);
		cc += sky_sun_col * (pow(sd, 5.0) * 0.45 * afterglow()) * (1.0 - core);
		cc += sky_under * (1.0 - 0.7 * h) * (0.30 + 0.70 * saz * saz) * (1.0 - 0.55 * core);
		acc += cc * a * left;
		left *= 1.0 - a;
		if (left < 0.03) break;
	}
	float o = 1.0 - left;
	return vec4(o > 1e-3 ? acc / o : sky_col, o);
}

float cloud_d(float n) {
	float th = 1.0 - cloud_cover + sky_night.w;
	return smoothstep(th - cloud_soft * 0.5, th + cloud_soft * 0.5, n);
}

void sky() {
	vec3 d = normalize(EYEDIR);
	vec3 col;
	float dens = 0.0;
	if (d.y >= 0.0) {
		float hz = pow(1.0 - d.y, horizon_power);
		col = mix(sky_zenith, sky_horizon, hz);
		float sd = max(dot(d, sky_sun), 0.0);
		col += sky_sun_col * (pow(sd, 6.0) * 0.18 + pow(sd, 48.0) * 0.35) * sky_misc.x;
		col += sky_sun_col * pow(sd, 500.0) * 0.9 * clamp(sky_dusk.r * 1.5, 0.0, 1.0) * sky_misc.x; // 낮은 해는 둘레의 공기가 번져 보인다 (#39)

		// 노을: 해가 있는 쪽의 낮은 하늘에만 번진다. 온 하늘의 지평선을 물들이면 그늘까지 갈색이 된다
		vec2 az = normalize(d.xz + vec2(1e-5)) * normalize(sky_sun.xz + vec2(1e-5));
		float dw = pow(max(0.5 + 0.5 * (az.x + az.y), 0.0), 3.0) * pow(1.0 - d.y, 7.0);
		if (AT_CUBEMAP_PASS) {
			// 땅을 비추는 빛: 노을을 그대로 더하면 땅 전체가 붉게 물든다
			col += sky_dusk * dw * 0.40;
		} else {
			// 노을은 푸른빛이 공기에 흩어져 빠진 자리다. 더하기만 하면 분홍빛 흰색이 되므로 푸른빛을 먼저 뺀다
			col = col * mix(vec3(1.0), vec3(0.86, 0.66, 0.40), dw * clamp(sky_dusk.r * 1.5, 0.0, 1.0)) + sky_dusk * dw;
		}
		// 해를 등진 쪽: 낮은 하늘에 분홍 띠가 걸리고, 그 밑으로 지구의 그늘이 푸르게 차오른다 (#39)
		float anti = max(0.5 - 0.5 * (az.x + az.y), 0.0); // 0보다 작아지면 sqrt가 NaN이 되고, 큐브맵으로 번져 그늘이 까매진다
		float bh = (d.y - 0.17) / 0.11;
		col += sky_belt.rgb * anti * sqrt(anti) * exp(-bh * bh);
		col *= mix(vec3(1.0), vec3(0.80, 0.87, 0.98), sky_belt.a * anti * anti * smoothstep(0.15, 0.02, d.y));

		// 구름
		// 구름의 면은 땅처럼 둥글게 휜다. 평평한 면에 거리의 끝만 두면(d.y를 0.035에서 자르면) 수평선 바로 위의 구름이
		// 세로 막대로 늘어났다(사용자가 보낸 폰의 사진에서 찾음). 0.005는 2 * 높이 / 반지름이고, 수평선에서 약 62 km 앞까지 본다.
		float t = 2.0 * (cloud_height - sky_eye.y) / (d.y + sqrt(d.y * d.y + 0.005));
		vec2 wp = sky_eye.xz + d.xz * t;
		if (!AT_CUBEMAP_PASS) wp -= cloud_wind * cloud_time;
		vec2 uv = wp / cloud_scale;
		float th = 1.0 - cloud_cover + sky_night.w;
		if (cloud_vol > 0.5 && !AT_CUBEMAP_PASS) {
			vec4 v = d.y > 0.004 ? cloud_volume(d, sky_eye, col, sd) : vec4(0.0);
			float far = smoothstep(0.32, 0.0, d.y);
			dens = v.a * smoothstep(0.0, 0.06, d.y) * cloud_opacity;
			col = mix(col, mix(v.rgb, sky_horizon * 1.02, far * 0.55), dens);
		} else {
		float n = cloud_v2 > 0.5 ? cloud_n2(uv, th) : cloud_n(uv);
		dens = cloud_d(n);
		if (dens > 0.0) {
			vec2 ts = normalize(sky_sun.xz + vec2(1e-4)) * (260.0 / cloud_scale);
			vec3 cc;
			if (cloud_v2 > 0.5) {
				// 두께: 문턱값 위로 얼마나 올라왔나. 밑에서 올려다보면 두꺼운 속은 해를 가려 잿빛이고,
				// 얇은 가장자리와 해 쪽의 둘레는 빛이 비쳐 밝다. 그늘은 흐린 밉맵에서 읽어 얼룩이 지지 않게 한다.
				float thick = 1.0 - exp(-max(n - th, 0.0) * 7.0);
				float nb = texture(cloud_tex, uv, 2.0).r;
				float tb = 1.0 - exp(-max(nb - th, 0.0) * 6.0);
				float nbs = texture(cloud_tex, uv + ts, 2.0).r;
				float side = clamp((nbs - nb) * 3.0, -1.0, 1.0); // +: 해 쪽이 더 두껍다 (이쪽은 그늘진 옆면)
				float under = smoothstep(0.05, 0.5, d.y); // 머리 위로 갈수록 구름의 밑면이 보인다
				float shade = clamp(tb * mix(0.45, 0.95, under) + side * 0.3 - (1.0 - thick) * 0.25, 0.0, 1.0);
				shade = shade * shade * (3.0 - 2.0 * shade);
				cc = mix(sky_cloud_lit, sky_cloud_shade, shade);
				// 해 쪽의 얇은 가장자리: 은빛 둘레
				float rimlit = (1.0 - thick) * (1.0 - smoothstep(-0.2, 0.4, side));
				cc += sky_sun_col * (pow(sd, 4.0) * 0.5 + 0.06) * rimlit * afterglow();
				// 얇은 곳은 뒤의 하늘빛이 비친다
				cc = mix(cc, col, (1.0 - thick) * 0.15);
			} else {
				float n2 = cloud_n(uv + ts);
				float thick = clamp((n - (1.0 - cloud_cover)) * 3.0, 0.0, 1.0);
				float shade = clamp((n2 - n) * 4.0 + thick * 0.55, 0.0, 1.0);
				cc = mix(sky_cloud_lit, sky_cloud_shade, shade);
				cc += sky_sun_col * pow(sd, 5.0) * (1.0 - thick) * 0.45 * afterglow();
			}
			// 먼 구름은 지평선의 옅은 공기에 묻힌다
			float far = smoothstep(0.32, 0.0, d.y);
			cc = mix(cc, sky_horizon * 1.02, far * 0.55);
			dens *= smoothstep(0.0, 0.06, d.y) * cloud_opacity;
			col = mix(col, cc, dens);
		}
		}
		if (!AT_CUBEMAP_PASS) {
			float disc = smoothstep(sun_disc - 0.00002, sun_disc + 0.00001, dot(d, sky_sun));
			col += sky_sun_col * disc * sky_misc.z * (1.0 - dens);
		}
	} else {
		float c = clamp(-d.y, 0.0, 1.0);
		col = mix(sky_ground_h, sky_ground_b, clamp(1.0 - pow(1.0 - c, 50.0), 0.0, 1.0));
	}
	if (!AT_CUBEMAP_PASS) col *= sky_misc.y;
	if (sky_veil.a > 0.0) { // 낮은 하늘일수록 비와 눈이 섞인 공기를 길게 지난다. 수평선에서는 땅에 끼는 공기(haze.gdshaderinc)처럼 다 가려서
		// 물과 하늘이 이어지고, 위쪽은 옅게 덮어서 비구름의 밑면이 보인다
		float thick = 1.0 - exp(-sky_veil.a * 130.0 / max(d.y, 0.004) * smoothstep(0.62, 0.02, d.y));
		float hs = max(0.5 + 0.5 * dot(normalize(d.xz + vec2(1e-4)), haze_az.xy), 0.0); // 산에 낀 공기와 같은 색 (haze_rgb)
		vec3 hc = sky_veil.rgb * mix(haze_back, vec3(1.0), smoothstep(0.0, 0.85, hs)) + haze_sun * pow(hs, 6.0);
		col = mix(col, hc / (AT_CUBEMAP_PASS ? max(sky_misc.y, 0.05) : 1.0), thick);
	}
	if (!AT_CUBEMAP_PASS) {
		if (d.y > 0.0 && sky_moon.w + sky_night.x > 0.0) { // 밤하늘 (#41)
			float px = max(length(dFdx(EYEDIR)), length(dFdy(EYEDIR))); // 화소 하나의 각
			vec4 mn = sky_moon.w > 0.0 ? night_moon(d, px) : vec4(0.0);
			float open = 1.0 - dens;
			if (sky_night.x > 0.0) col += night_stars(d, px) * sky_night.x * open * smoothstep(0.03, 0.30, d.y) * (1.0 - mn.a);
			if (sky_night.z > 0.0) col += night_aurora(d, haze_time, cloud_tex) * sky_night.z * (0.15 + 0.85 * open);
			vec3 hl = night_halo(d) * sky_moon.w * (1.0 + 1.2 * dens);
			// 달의 원반에는 달무리를 더하지 않는다. 더하면 어두운 바다의 무늬가 하얗게 묻힌다. 이지러진 쪽은 둘레의 하늘빛으로 둔다
			col = mix(col + hl, mn.rgb * 0.17 * sky_moon.w + col * 0.30, mn.a * (1.0 - 0.45 * dens));
		}
		if (mist.a > 0.0) { // 낮은 하늘도 물안개에 잠긴다. 빛줄기는 산과 이어진다 (#40)
			float mt = mist.a * MIST_H * exp(-max(sky_eye.y, 0.0) / MIST_H) / max(d.y, 0.003);
			col = mix(col, mist_rgb(d, sky_sun), 1.0 - exp(-min(mt, mist.a * 3000.0)));
			col += mist_shafts(d, sky_sun);
		}
	}
	else {
		col *= sky_light;
		col += vec3(0.010, 0.050, 0.024) * sky_night.z * max(d.y, 0.0); // 오로라의 빛이 눈과 땅에 옅게 어린다 (#41)
	}
	if (review_mask > 0.5 && !AT_CUBEMAP_PASS) col = rm_color(dens > 0.5 ? RM_CLOUD : RM_SKY);
	// 해가 질 때 (#39): 땅을 비추는 빛은 구름의 붉은빛을 덜어 낸다. 그대로 두면 모래와 나무가 모두 자줏빛으로 물든다
	if (AT_CUBEMAP_PASS) {
		float dl = dot(col, vec3(0.2126, 0.7152, 0.0722));
		col = mix(col, dl * vec3(0.93, 0.99, 1.13), 0.70 * clamp(sky_dusk.r * 4.0, 0.0, 1.0)) * sky_misc.w;
	}
	COLOR = col;
}
