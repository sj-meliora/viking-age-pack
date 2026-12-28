// 레이드 배의 노 젓는 사람 (#64, Claude가 정한 결정). 꼭짓점이 간 자리를 그림에서 읽는다. crew.gd가 만들고, testrun.gd의 --test=bakecrew가 굽는다.
// 그림의 가로는 꼭짓점(첫 칸은 목의 자리), 세로는 때다: 노를 낮게 든 벌, 높게 든 벌, 쉬는 벌이 차례로 있다. 세로로 섞어 읽으므로 때의 사이가 이어진다.
// 사람마다 넷: 젓는 때(0~1), 노를 든 정도(0~1), 젓는 몫(0이면 쉰다), 저마다 다른 수
shader_type spatial;

uniform sampler2D pose : filter_linear, repeat_disable;
uniform sampler2D norm : filter_linear, repeat_disable;
uniform sampler2D color_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float side = 1.0;
uniform vec3 rows = vec3(32.0, 8.0, 74.0); // 젓는 때의 수, 쉬는 때의 수, 그림의 세로

varying flat vec4 who;

vec3 turn_y(vec3 p, float a) {
	return vec3(p.x * cos(a) + p.z * sin(a), p.y, p.z * cos(a) - p.x * sin(a));
}

void vertex() {
	vec4 c = INSTANCE_CUSTOM;
	who = c;
	vec3 y = (vec3(c.x * rows.x, c.x * rows.x + rows.x + 1.0, fract(TIME * (0.20 + 0.06 * c.w) + c.w * 7.0) * rows.y + 2.0 * rows.x + 2.0) + 0.5) / rows.z;
	float d = c.y;
	vec3 p = mix(mix(textureLod(pose, vec2(UV2.x, y.x), 0.0).xyz, textureLod(pose, vec2(UV2.x, y.y), 0.0).xyz, d), textureLod(pose, vec2(UV2.x, y.z), 0.0).xyz, 1.0 - c.z);
	vec3 n = mix(mix(textureLod(norm, vec2(UV2.x, y.x), 0.0).xyz, textureLod(norm, vec2(UV2.x, y.y), 0.0).xyz, d), textureLod(norm, vec2(UV2.x, y.z), 0.0).xyz, 1.0 - c.z) * 2.0 - 1.0;
	// 고개를 저마다 다른 쪽으로 천천히 돌린다
	float u0 = 0.5 / float(textureSize(pose, 0).x);
	vec3 neck = mix(textureLod(pose, vec2(u0, y.x), 0.0).xyz, textureLod(pose, vec2(u0, y.z), 0.0).xyz, 1.0 - c.z);
	float a = COLOR.b * (0.30 * sin(TIME * (0.23 + 0.2 * c.w) + c.w * 40.0) + 0.5 * (fract(c.w * 17.0) - 0.5)) * mix(1.6, 0.6, c.z);
	p = neck + turn_y(p - neck, a);
	n = turn_y(n, a);
	VERTEX = p * vec3(side, 1.0, 1.0);
	NORMAL = normalize(n * vec3(side, 1.0, 1.0));
}

// 천의 색: 물들이지 않은 양털(흰 양, 잿빛 양, 갈색 양)이 가장 많고, 꼭두서니의 붉은색과 자작나무 잎의 누런색이 드물게 섞인다.
// 대청의 파란색은 쓰지 않는다. 주인공의 튜닉이 파란색이라, 사람들 사이에서 주인공이 눈에 띄게 한다
const vec3 WOOL[8] = vec3[8](vec3(0.130, 0.096, 0.064), vec3(0.205, 0.172, 0.128), vec3(0.064, 0.050, 0.040), vec3(0.145, 0.050, 0.032),
	vec3(0.165, 0.118, 0.056), vec3(0.092, 0.084, 0.074), vec3(0.098, 0.066, 0.040), vec3(0.150, 0.138, 0.120));
const vec3 HAIR[5] = vec3[5](vec3(0.300, 0.205, 0.105), vec3(0.120, 0.070, 0.038), vec3(0.200, 0.085, 0.035), vec3(0.050, 0.034, 0.024), vec3(0.260, 0.235, 0.205));

void fragment() {
	vec4 t = texture(color_tex, UV);
	vec3 c = t.rgb;
	c.gb = max(c.gb, c.r * vec2(0.50, 0.33)); // 옷에 가려지던 살의 끝은 짙은 붉은색이라, 깃 둘레가 붉은 고리로 보인다
	float lum = dot(c, vec3(0.3, 0.59, 0.11));
	int k = int(fract(who.w * 23.7) * 8.0);
	float blue = COLOR.r * smoothstep(0.0, 0.02, c.b - c.r); // 허리띠와 깃의 색은 둔다
	c = mix(c, WOOL[k] * clamp(lum / 0.030, 0.35, 1.8), blue);
	c = mix(c, mix(c, WOOL[(k * 3 + 2) % 8] * 0.6, 0.6) * clamp(lum / 0.028, 0.5, 1.6), COLOR.g);
	c = mix(c, HAIR[int(fract(who.w * 61.3) * 5.0)] * clamp(lum / 0.095, 0.25, 2.2), 1.0 - t.a);
	ALBEDO = c;
	ROUGHNESS = 0.92;
	SPECULAR = 0.18;
}
