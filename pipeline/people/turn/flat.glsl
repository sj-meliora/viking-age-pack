#version 330
in vec3 vb; in vec2 vuv; flat in float vk; out vec4 o;
uniform sampler2D t_skin; uniform sampler2D t_hair; uniform sampler2D t_cloth; uniform vec4 gaze; uniform vec3 eye; // 눈알이 놓인 자리(가운데 uv, 크기)
void main(){
	vec4 c = vk < 0.5 ? texture(t_skin, vuv) : (vk < 1.5 ? texture(t_hair, vuv) : (vk < 2.5 ? texture(t_cloth, vuv) : texture(t_skin, vuv - (vk > 3.5 ? gaze.zw : gaze.xy) * eye.z * 0.5)));
	if (vk > 0.5 && vk < 1.5 && c.a < 0.5) discard;
	if (vk > 2.5) { // 눈꺼풀의 그늘과 맺힌 빛: 게임의 셰이더(skin.gdshader)와 같은 식
		vec2 q = (vuv - eye.xy) / eye.z * 2.0 - 1.0; float x = q.x * (vk > 3.5 ? -1.0 : 1.0);
		float a = x - 0.08, b = x - 0.05; float top = -0.36 + a * a * (a < 0.0 ? 0.41 : 0.42), low = 0.50 - b * b * (b < 0.0 ? 0.09 : 0.25); float u = max(q.y - top, 0.0);
		vec3 l = pow(c.rgb, vec3(2.2)) * (1.0 - 0.80 * exp(-u * u / 0.0022)) * (1.0 - 0.50 * exp(-u / 0.17)) * (1.0 - 0.32 * exp(-max(low - q.y, 0.0) / 0.06));
		l *= mix(vec3(1.0), vec3(0.62, 0.36, 0.32), smoothstep(0.52, 1.0, -x)) * mix(vec3(1.0), vec3(0.34, 0.25, 0.22), smoothstep(0.58, 1.08, x));
		float g = pow((q.x + 0.08) / 0.07, 2.0) + pow((q.y - top - 0.17) / 0.05, 2.0); c.rgb = pow(l + 0.26 * exp(-g), vec3(1.0 / 2.2));
	}
	o = vec4(c.rgb, 1.0);
}
