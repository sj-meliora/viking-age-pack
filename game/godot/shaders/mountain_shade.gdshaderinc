// 산의 그늘과, 마당에서 해가 진 뒤에도 벽의 위쪽에 남는 볕 (#39, scripts/mountain_shade.gd)
global uniform vec4 far_sun; // rgb: 가까운 곳의 직사광에서 빠진 만큼의 해의 빛(선형), a: 산의 그늘을 넣는 정도 (늦은 오후와 밤은 0)
global uniform vec3 sky_sun; // 해가 있는 쪽
uniform sampler2D mtn_shade : filter_linear, repeat_disable; // 자리마다 이 높이(m) 아래는 그늘이다
uniform vec4 mtn_rect = vec4(0.0, 0.0, 1.0, 1.0); // (x0, z0, 1/폭, 1/깊이)
const float MTN_SOFT = 16.0; // 그늘의 가장자리의 폭의 반(m). 해가 원반이라 1.5 km 앞의 산이 만든 가장자리는 이만큼 번진다

// 이 자리에 드는 볕 (0: 산의 그늘, 1: 볕)
float mtn_lit(vec3 wp) {
	if (far_sun.a < 0.001) return 1.0;
	float s = textureLod(mtn_shade, (wp.xz - mtn_rect.xy) * mtn_rect.zw, 0.0).r;
	return mix(1.0, smoothstep(s - MTN_SOFT, s + MTN_SOFT, wp.y), far_sun.a);
}
