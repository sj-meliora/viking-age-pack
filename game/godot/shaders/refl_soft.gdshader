// 물에 비친 그림을 흐린 판: world.gd가 반사 카메라의 그림(src)을 8분의 1 크기로 줄이며 흐린다.
// 물의 셰이더는 그림에 담지 못한 잔물결이 비친 그림을 옆으로 넓게 흩뜨리는 곳(가까운 물)에서 이 판을 섞어 읽는다:
// 가는 폭포가 물결의 등성이마다 가는 흰 실선으로 비쳐 떨리지 않고, 부드러운 빛기둥으로 비친다 (#27). (Claude가 정한 결정)
shader_type canvas_item;
render_mode unshaded;

uniform sampler2D src : filter_linear, repeat_disable;
uniform vec2 src_px = vec2(0.0015625, 0.0034722); // 원래 그림의 화소 하나의 크기(uv, 640×288일 때)
uniform float sigma = 6.0; // 흐리는 폭(원래 그림의 화소)

void fragment() {
	vec3 c = vec3(0.0);
	float w = 0.0;
	// 원래 그림의 화소 2개마다 하나씩(쌍선형으로 2×2를 함께 읽는다) ±12 화소를 읽어 가우스로 더한다
	for (int j = -6; j < 6; j++) {
		for (int i = -6; i < 6; i++) {
			vec2 o = vec2(float(i) + 0.5, float(j) + 0.5) * 2.0;
			float g = exp(-dot(o, o) / (2.0 * sigma * sigma));
			c += texture(src, UV + o * src_px).rgb * g;
			w += g;
		}
	}
	COLOR = vec4(c / w, 1.0);
}
