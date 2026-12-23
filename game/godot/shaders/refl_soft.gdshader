// 물에 비친 그림을 미리 흐린 판: world.gd가 반사 카메라의 그림(src)을 네 단계로 흐려 한 장에 모아 담는다.
// 물의 셰이더는 물결이 비친 그림을 흩뜨리는 폭에 맞는 두 단계를 섞어 읽는다. 전에는 또렷한 그림의 떨어진 네 자리를 읽어
// 섞었는데, 흐림의 폭이 넓은 먼 물에서는 흐려지지 않고 바위와 선착장, 산의 윤곽이 네 벌의 복사본으로 찍혔다: 사용자가
// 폰에서 "물 위에 못보던 사각형 그림자? 얼룩?"으로 본 것이다 (#29, Claude가 정한 결정).
// - 왼쪽(폭의 8/9): 옆으로는 거의 흐리지 않은 판. 먼 물이 읽는다.
// - 오른쪽(1/9): 옆으로도 넓게(sigma_h) 흐린 판. 가까운 물이 읽는다: 가는 폭포가 물결의 등성이마다 흰 실선으로 떨리지 않는다 (#27).
// - 위에서 아래로 네 단계: 세로 흐림 0.006, 0.012, 0.024, 0.048(그림의 세로 길이에 대한 비율), 높이는 8:4:2:1.
shader_type canvas_item;
render_mode unshaded;

uniform sampler2D src : filter_linear, repeat_disable;
uniform vec2 src_px = vec2(0.0015625, 0.0034722); // 원래 그림의 화소 하나의 크기(uv, 640×288일 때)
uniform float sigma_h = 0.025;
uniform float hy = 2.0; // 반사 그림의 수평선이 놓이는 줄(uv). 그 아래(물 밑에서 본 땅)는 읽지 않는다

void fragment() {
	float wide = step(8.0 / 9.0, UV.x);
	float u = wide > 0.5 ? UV.x * 9.0 - 8.0 : UV.x * 9.0 / 8.0;
	float y = UV.y * 15.0;
	int k = y < 8.0 ? 0 : y < 12.0 ? 1 : y < 14.0 ? 2 : 3;
	float n = exp2(float(3 - k));
	float v = (y - (16.0 - 2.0 * n)) / n;
	float sv = 0.006 * exp2(float(k)) / src_px.y;              // 화소로 적은 세로 흐림
	float sh = wide > 0.5 ? sigma_h / src_px.x : max(0.19 * sv * src_px.y / src_px.x, 0.8);
	int nv = int(ceil(sv * 1.2));                              // 화소 2개마다 하나씩(쌍선형으로 둘을 함께 읽는다) ±2.4σ
	float hs = wide > 0.5 ? 4.0 : 2.0;
	int nh = int(ceil(sh * 2.2 / hs));
	vec3 c = vec3(0.0);
	float w = 0.0;
	for (int j = -nv; j < nv; j++) {
		float oy = (float(j) + 0.5) * 2.0;
		float gy = exp(-oy * oy / (2.0 * sv * sv));
		float vy = clamp(min(v + oy * src_px.y, hy), 0.002, 0.998);
		for (int i = -nh; i < nh; i++) {
			float ox = (float(i) + 0.5) * hs;
			float g = gy * exp(-ox * ox / (2.0 * sh * sh));
			c += texture(src, vec2(clamp(u + ox * src_px.x, 0.002, 0.998), vy)).rgb * g;
			w += g;
		}
	}
	COLOR = vec4(c / w, 1.0);
}
