#version 330
in vec3 vb; in vec2 vuv; flat in float vk; out vec4 o;
uniform sampler2D t_skin; uniform sampler2D t_hair; uniform sampler2D t_cloth; uniform vec4 gaze; uniform vec3 eye; // 눈알이 놓인 자리(가운데 uv, 크기)
uniform vec4 lid_top = vec4(0.08, -0.36, 0.41, 0.42), lid_low = vec4(0.05, 0.50, 0.09, 0.25), glint = vec4(0.0); uniform vec3 lid_dark = vec3(0.80, 0.50, 0.32); uniform vec2 corner = vec2(1.0); // 인물마다의 눈매 (conf.LOOK)
void main(){
	vec4 c = vk < 0.5 ? texture(t_skin, vuv) : (vk < 1.5 ? texture(t_hair, vuv) : (vk < 2.5 ? texture(t_cloth, vuv) : texture(t_skin, vuv - (vk > 3.5 ? gaze.zw : gaze.xy) * eye.z * 0.5)));
	if (vk > 0.5 && vk < 1.5 && c.a < 0.5) discard;
	if (vk > 2.5) { // 눈꺼풀의 그늘과 맺힌 빛: 게임의 셰이더(skin.gdshader)와 같은 식
		vec2 q = (vuv - eye.xy) / eye.z * 2.0 - 1.0; float x = q.x * (vk > 3.5 ? -1.0 : 1.0);
		float a = x - lid_top.x, b = x - lid_low.x; float top = lid_top.y + a * a * (a < 0.0 ? lid_top.z : lid_top.w), low = lid_low.y - b * b * (b < 0.0 ? lid_low.z : lid_low.w); float u = max(q.y - top, 0.0);
		vec3 l = pow(c.rgb, vec3(2.2)) * (1.0 - lid_dark.x * exp(-u * u / 0.0022)) * (1.0 - lid_dark.y * exp(-u / 0.17)) * (1.0 - lid_dark.z * exp(-max(low - q.y, 0.0) / 0.06));
		l *= mix(vec3(1.0), vec3(0.62, 0.36, 0.32), corner.x * smoothstep(0.52, 1.0, -x)) * mix(vec3(1.0), vec3(0.34, 0.25, 0.22), corner.y * smoothstep(0.58, 1.08, x));
		float g = pow((q.x + 0.08) / 0.07, 2.0) + pow((q.y - top - 0.17) / 0.05, 2.0); vec2 h = q - (vk > 3.5 ? gaze.zw : gaze.xy) - glint.xy;
		c.rgb = pow(l + (glint.w > 0.0 ? glint.w * vec3(0.90, 0.97, 1.0) * (1.0 - smoothstep(0.35, 1.0, pow(pow(abs(h.x) / glint.z, 3.0) + pow(abs(h.y) / glint.z, 3.0), 0.3333))) * smoothstep(0.02, 0.08, u) : vec3(0.26 * exp(-g))), vec3(1.0 / 2.2));
	}
	o = vec4(c.rgb, 1.0);
}
