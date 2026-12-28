shader_type canvas_item;
// 동그란 미니맵 (#91): 지도 그림에서 주인공 둘레를 읽어 그린다. 지도를 화소 단위로 옮기지 않고 셰이더가 사이를 읽으므로 걸을 때 떨리지 않는다.
uniform sampler2D chart : source_color, repeat_disable, filter_linear_mipmap;
uniform vec2 mid = vec2(0.5);   // 가운데의 자리 (그림의 0~1)
uniform vec2 span = vec2(0.1);  // 가운데에서 가장자리까지 (그림의 0~1)
uniform float turn = 0.0;       // 지도를 돌린 각 (rad)
uniform float look = 0.0;       // 카메라가 보는 쪽의 화면의 각 (rad)
uniform vec2 eye = vec2(0.0);    // 내가 있는 자리 (가운데가 0, 가장자리가 1). 지도를 끌면 가운데에서 벗어난다
uniform float dim = 1.0;        // 밤에는 어둡게 한다

void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	float r = length(p);
	float e = fwidth(r);
	float c = cos(turn), s = sin(turn);
	vec2 q = vec2(p.x * c + p.y * s, -p.x * s + p.y * c);
	vec3 col = texture(chart, mid + q * span).rgb;
	// 보는 쪽의 부채꼴
	vec2 o = p - eye;
	float d = length(o);
	float a = abs(mod(atan(o.y, o.x) - look + PI, TAU) - PI);
	float w = e / max(d, 0.02);
	col = mix(col, vec3(1.0), 0.30 * (1.0 - smoothstep(0.45 - w, 0.45 + w, a)) * (1.0 - smoothstep(0.72 - e, 0.72 + e, d)));
	col *= dim;
	// 테두리: 바깥은 검고 안은 희다. 눈밭과 밤하늘 앞에서 모두 보인다
	col = mix(col, vec3(0.95) * mix(0.75, 1.0, dim), smoothstep(0.945 - e, 0.945 + e, r));
	col = mix(col, vec3(0.08), smoothstep(0.970 - e, 0.970 + e, r));
	COLOR = vec4(col, COLOR.a * (1.0 - smoothstep(1.0 - 2.0 * e, 1.0, r)) * mix(0.95, 1.0, smoothstep(0.9, 0.95, r)));
}
