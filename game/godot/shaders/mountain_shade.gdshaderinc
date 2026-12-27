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

#ifdef NEAR_SUN
// 마당 서쪽의 바위 등성이가 스스로와 그 밑의 풀밭에 드리우는 그늘 (#30, world.gd의 _ridge_shade). 땅은 엔진의 그림자를 드리우지 않아서,
// 해를 등진 벽에서 튀어나온 면마다 바위 뒤로 해가 비친 듯 희게 떴다. 가까운 땅은 먼 산의 그늘을 읽지 않으므로 같은 그림 자리를 쓴다.
uniform float ridge_k = 0.0; // 0이면 그늘을 넣지 않는다
const float RIDGE_SOFT = 0.45; // 그늘의 가장자리의 폭(높이, m)
float ridge_lit(vec3 wp) {
	vec2 u = (wp.xz - mtn_rect.xy) * mtn_rect.zw;
	if (ridge_k < 0.001 || u.x <= 0.0 || u.x >= 1.0 || u.y <= 0.0 || u.y >= 1.0) return 1.0;
	float s = textureLod(mtn_shade, u, 0.0).r;
	return mix(1.0, smoothstep(s - RIDGE_SOFT, s, wp.y), ridge_k * (1.0 - smoothstep(0.72, 1.0, u.x)));
}
#endif
