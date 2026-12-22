// 가까운 바위의 판과 틈: 먼 벽에 쓰는 벼랑의 그림(assets/ground/cliff.png)을 작게(19 m와 5.3 m) 읽는다.
// 바위 언덕(terrain.gdshader)과 그 위의 바위 덩어리(rock.gdshader)가 같은 자리에서 읽으므로 틈이 둘에 걸쳐 이어진다.
// (전에는 어디나 같은 잔 얼룩이라 콘크리트 언덕에 돌을 얹은 것처럼 보였다.) (#30, Claude가 정한 결정)
uniform sampler2D joint_map : repeat_enable, filter_linear_mipmap_anisotropic;
uniform float joint_on = 1.0;    // 시험용: 0이면 옛 바위로 그린다
uniform float joint_nk = 0.8;    // 굴곡의 세기
uniform float joint_bias = 1.5;  // 폰에서 반짝이지 않게 조금 흐린 밉맵에서 읽는다

// 돌려주는 값: xyz는 세계 좌표의 기울기, 밝기와 턱은 bt에 담는다
vec3 rock_joints(vec3 p, vec3 n, out vec2 bt) {
	vec2 w = pow(abs(n.xz) + 1e-4, vec2(3.0));
	w /= (w.x + w.y);
	float skew = p.y * 0.18; // 편마암의 층은 수평이 아니라 조금 기울어 있다
	vec2 ua = vec2(p.z + skew, -p.y - p.z * 0.16);
	vec2 ub = vec2(p.x + skew, -p.y - p.x * 0.13);
	vec4 a1 = texture(joint_map, ua / 19.0, joint_bias);
	vec4 a2 = texture(joint_map, ua / 5.3 + 0.37, joint_bias);
	vec4 b1 = texture(joint_map, ub / 19.0 + 0.21, joint_bias);
	vec4 b2 = texture(joint_map, ub / 5.3 + 0.63, joint_bias);
	vec4 a = a1 * 0.62 + a2 * 0.38;
	vec4 b = b1 * 0.62 + b2 * 0.38;
	vec2 ga = (a.rg * 2.0 - 1.0) * 2.4 * w.x;
	vec2 gb = (b.rg * 2.0 - 1.0) * 2.4 * w.y;
	bt = a.ba * w.x + b.ba * w.y;
	vec3 d = vec3(gb.x, ga.y + gb.y, ga.x);
	// 가장 센 굴곡을 누른다: 해를 받는 턱이 분필로 그은 흰 줄처럼 보였다
	return d / (1.0 + length(d) * 0.55);
}
