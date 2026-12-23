// 눈 (#33, Claude가 정한 결정): 계절이 겨울이면 world.gd가 snow_amount를 1로 올린다. 여름에는 0이라서 아래의 셈을 모두 건너뛴다.
// 재료마다 셰이더가 눈이 앉을 자리(위를 보는 면, 턱, 갓의 윗면)를 정하고, 눈의 빛과 거칠기는 여기의 값을 함께 쓴다.
global uniform float snow_amount;
const vec3 SNOW_COL = vec3(0.70, 0.735, 0.79); // 선형. 묵은 눈은 갓 내린 눈(0.9)보다 어둡고, 하늘빛을 받아 조금 푸르다
const float SNOW_ROUGH = 0.82;
const float SNOW_SPEC = 0.22;

// 위를 보는 정도(up, 세계 법선의 y)에 노이즈(nz, 0~1)를 섞어서 눈이 앉은 가장자리를 들쭉날쭉하게 한다
float snow_on(float up, float nz, float lo, float hi) {
	return snow_amount * smoothstep(lo, hi, up + (nz - 0.5) * 0.4);
}
