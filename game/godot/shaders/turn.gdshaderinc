// 고개를 돌릴 때의 명암. 원본 영상은 빛이 카메라 쪽에 붙어 있어서, 같은 살도 보는 각도에 따라 밝기가 다르다. 정면과 두 각도에서 잰
// 배율의 지도(pipeline/people/turn/angle.py)를 카메라의 각도로 이어서 곱한다. 층은 오른쪽에서 왼쪽으로 다섯이고 가운데가 정면이다.
// 두 영상의 빛은 어느 쪽에서 보든 화면의 오른쪽 앞에서 든다. 오른쪽을 볼 때 빛의 좌우를 뒤집었더니 코와 이마가 어둡고 볼이 밝아서 다른 얼굴로 보였다 (2026-12-26)
uniform sampler3D turn_map : filter_linear, repeat_disable;
uniform vec3 turn_at = vec3(0.0);                   // 지도를 잰 두 각도(도)와 세기. 세기가 0이면 쓰지 않는다

// eye: 고개를 돌리기 전의 방향으로 본 카메라 쪽
vec3 turned(vec2 uv, vec3 eye) {
	if (turn_at.z <= 0.0) return vec3(1.0);
	float yaw = degrees(atan(eye.x, eye.z));
	float a = abs(yaw);
	float i = a < turn_at.x ? a / turn_at.x : 1.0 + min((a - turn_at.x) / (turn_at.y - turn_at.x), 1.0);
	float k = turn_at.z * (1.0 - smoothstep(105.0, 150.0, a)); // 뒤에서 볼 때의 자료는 없다
	return exp2((textureLod(turn_map, vec3(uv, (2.5 + sign(yaw) * i) / 5.0), 0.0).rgb * 255.0 - 128.0) / 127.0 * k);
}
