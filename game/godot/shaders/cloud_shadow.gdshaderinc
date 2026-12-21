// 구름의 그늘: 하늘(sky.gdshader)과 같은 구름 텍스처와 값을 읽어, 땅의 한 점에서 해 쪽으로 쏜 선이 구름의 평면에
// 닿는 자리의 구름 밀도를 돌려준다. 값은 world.gd의 apply_mood가 전역 값으로 넣는다.
global uniform float cloud_time;
global uniform vec3 sun_dir;
global uniform vec4 cloud_params; // 덮는 정도, 가장자리의 부드러움, 텍스처 한 장의 넓이(m), 높이(m)
global uniform vec2 cloud_wind;
global uniform sampler2D cloud_map;

float cloud_shadow(vec3 wp) {
	vec3 sd = normalize(sun_dir);
	float t = (cloud_params.w - wp.y) / max(sd.y, 0.08);
	vec2 q = wp.xz + sd.xz * t - cloud_wind * cloud_time;
	vec2 uv = q / cloud_params.z;
	float n = textureLod(cloud_map, uv, 2.0).r - (textureLod(cloud_map, uv * 3.3 + vec2(0.37, 0.71), 2.0).g - 0.5) * 0.12;
	float th = 1.0 - cloud_params.x;
	return smoothstep(th - cloud_params.y - 0.04, th + cloud_params.y + 0.04, n);
}
