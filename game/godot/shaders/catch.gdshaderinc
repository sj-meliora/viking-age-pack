// 낚은 물고기의 몸짓과 겉면 (#62). 모형은 pipeline/structures/catch.py가 길이 1 m로 만든다: 머리가 +z, 등이 +y다. (Claude가 정한 결정)
uniform sampler2D tex : source_color, filter_linear_mipmap_anisotropic;
instance uniform vec3 swim = vec3(0.0); // 꼬리를 치는 폭(몸길이의 비율), 위상, 1이면 바닥에 누워서 위로만 친다

vec3 catch_bend(vec3 v) {
	float s = 0.5 - v.z; // 머리 0, 꼬리 1
	float k = swim.x * (s * s - 0.10 * (1.0 - s));
	float wave = sin(swim.y - s * 3.4);
	return v + vec3(k * mix(wave, abs(wave), swim.z), 0.0, 0.0);
}
