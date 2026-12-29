// 고개를 돌릴 때의 명암. 원본 영상은 빛이 카메라 쪽에 붙어 있어서, 같은 살도 보는 각도에 따라 밝기가 다르다. 정면과 두 각도에서 잰
// 배율의 지도(pipeline/people/turn/angle.py)를 카메라의 각도로 이어서 곱한다. 층은 오른쪽에서 왼쪽으로 다섯이고 가운데가 정면이다
uniform sampler3D turn_map : filter_linear, repeat_disable;
uniform vec3 turn_at = vec3(0.0);                   // 지도를 잰 두 각도(도)와 세기. 세기가 0이면 쓰지 않는다

uniform float swing = 0.0;                          // 앞빛과 명암의 좌우를 얼굴의 보이는 쪽에 맞춰 뒤집는 각(도). 원본 영상은 인물의 왼쪽만 보여 주어서 빛이 늘 화면의 오른쪽에서 든다. 그대로 두면 오른쪽 얼굴에서는 빛이 뒤통수 쪽에서 들고 목이 갈색으로 어두워졌다. 0이면 쓰지 않는다

// 왼쪽에서 보면 1, 오른쪽에서 보면 -1. 정면의 오른쪽 옆에서 서서히 넘어가고, 뒤에서는 0으로 모여 두 쪽이 이어진다
float side_of(vec3 eye) {
	if (swing <= 0.0) return 1.0;
	float yaw = degrees(atan(eye.x, eye.z));
	return clamp(1.0 + 2.0 * yaw / swing, -1.0, 1.0) * (1.0 - smoothstep(120.0, 180.0, abs(yaw)));
}

// eye: 고개를 돌리기 전의 방향으로 본 카메라 쪽
vec3 turned(vec2 uv, vec3 eye) {
	if (turn_at.z <= 0.0) return vec3(1.0);
	float yaw = degrees(atan(eye.x, eye.z));
	float a = abs(yaw);
	float i = a < turn_at.x ? a / turn_at.x : 1.0 + min((a - turn_at.x) / (turn_at.y - turn_at.x), 1.0);
	float n = float(textureSize(turn_map, 0).z);
	vec3 m = textureLod(turn_map, vec3(uv, (2.5 + sign(yaw) * i) / n), 0.0).rgb;
	float k = turn_at.z;
	if (n < 5.5) k *= 1.0 - smoothstep(105.0, 150.0, a);       // 층이 다섯이면 뒤에서 볼 때의 자료가 없다
	else if (a > turn_at.y) m = mix(m, textureLod(turn_map, vec3(uv, 5.5 / n), 0.0).rgb, (a - turn_at.y) / (180.0 - turn_at.y)); // 여섯째 층은 뒤에서 본 명암이다
	return exp2((m * 255.0 - 128.0) / 127.0 * k);
}
