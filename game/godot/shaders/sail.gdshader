// 네모돛 (#79, Claude가 정한 결정). 모양은 식으로 정한다: 위는 활대에 묶이고, 아래의 두 모서리는 줄이 당기고, 나머지는 바람에 부푼다.
// place의 식은 sailing.gd의 surface와 같다. 천은 폭 0.58 m의 모직 다섯 폭을 이어 붙였고, 본디 빛깔이 다른 두 양털을 번갈아 썼다.
// 해를 등지면 햇빛이 천을 비쳐 나온다. 두 겹인 솔기와 가장자리의 줄은 덜 비친다.
shader_type spatial;
// 그림자는 드리우기만 하고 받지 않는다. 얇은 천이 제 그림자를 받으면 해를 비껴 볼 때 얼룩이 진다
render_mode cull_disabled, shadows_disabled, diffuse_burley, specular_schlick_ggx;
#include "res://shaders/review_mask.gdshaderinc"
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
uniform sampler2D noise_b : repeat_enable, filter_linear_mipmap;
uniform vec2 size = vec2(2.9, 2.3);
uniform float belly = 0.62;
uniform float fill = 1.0;
uniform float luff = 0.0;
uniform float spread = 1.0;
uniform float clock = 0.0;
uniform vec3 wool_a : source_color = vec3(0.585, 0.515, 0.405);
uniform vec3 wool_b : source_color = vec3(0.485, 0.405, 0.300);
uniform float cloths = 5.0; // 이어 붙인 천의 폭 수
uniform float band = 1.0;   // 한 빛깔이 이어지는 폭 수. 물들인 줄무늬 돛은 여러 폭이 한 줄이다 (#64)
uniform float through = 0.42; // 비쳐 나오는 빛의 몫
global uniform float fsr_bias;

vec3 place(vec2 uv) {
	float u = uv.x * 2.0 - 1.0;
	float v = uv.y;
	float p = 1.0 - u * u;
	float q = 2.0 * v * (1.0 - 0.55 * v);
	float z = belly * fill * (p * q + 0.24 * (1.0 - p) * sin(PI * v));
	float shake = 0.16 * luff + 0.006;
	z += shake * smoothstep(0.0, 0.35, v) * (0.35 + 0.65 * abs(u)) * (sin(clock * 9.0 + u * 5.0 + v * 6.5) * 0.6 + sin(clock * 14.3 - u * 7.0 + v * 4.0) * 0.4);
	return vec3(u * 0.5 * size.x * mix(1.0, 1.03, v) * (1.0 - 0.035 * fill * sin(PI * v)), -v * size.y * spread + 0.20 * p * v * v * v * fill, z);
}

// 주름: 활대에 묶은 자리마다 아래로, 줄이 당기는 두 모서리에서 부채꼴로 얕게 잡힌다
float crease(vec2 uv) {
	float u = uv.x * 2.0 - 1.0;
	float h = 0.014 * cos(uv.x * PI * 2.0 * 11.0) * exp(-uv.y * 6.0);
	for (int i = 0; i < 2; i++) {
		vec2 d = vec2((i == 0 ? uv.x : 1.0 - uv.x) * size.x, (1.0 - uv.y) * size.y);
		float r = length(d);
		h += 0.020 * cos(atan(d.y, d.x) * 14.0) * smoothstep(0.03, 0.25, r) * exp(-r * 2.4) * (0.4 + 0.6 * fill);
	}
	h += 0.07 * (1.0 - spread) * sin(uv.y * 17.0 + 1.6 * sin(u * 2.6 + 0.8) + 0.7 * sin(u * 6.0)); // 내리는 동안 겹쳐 접힌다
	return h;
}

void vertex() {
	vec2 e = vec2(0.012, 0.0);
	vec3 p = place(UV) + vec3(0.0, 0.0, crease(UV));
	vec3 a = place(UV + e.xy) + vec3(0.0, 0.0, crease(UV + e.xy));
	vec3 b = place(UV + e.yx) + vec3(0.0, 0.0, crease(UV + e.yx));
	VERTEX = p;
	NORMAL = normalize(cross(b - p, a - p) * -1.0);
	if (NORMAL.z < 0.0) NORMAL = -NORMAL;
	// 부푼 돛의 위쪽은 아래를 보아서, 해가 높으면 그을린 것처럼 검어진다. 얇은 양털은 빛이 비치므로 위아래의 기울기를 줄여서 셈한다
	NORMAL = normalize(NORMAL * vec3(1.0, 0.40, 1.0));
}

void fragment() {
	float x = UV.x * cloths;
	float f = fract(x);
	float w = max(fwidth(x), 1e-4);
	float seam = 1.0 - smoothstep(0.022, 0.022 + w, min(f, 1.0 - f));
	vec2 m = vec2(UV.x * size.x, UV.y * size.y);
	float rim = 1.0 - smoothstep(0.022, 0.022 + fwidth(m.x) + fwidth(m.y), min(min(m.x, size.x - m.x), min(m.y, size.y - m.y)));
	float odd = mod(floor(x / band), 2.0);
	float cloud = texture(noise_a, m * 0.23 + vec2(floor(x) * 0.37, 0.0)).r;
	float weave = texture(noise_b, m * vec2(1.3, 0.35)).r;
	vec3 c = mix(wool_a, wool_b, odd);
	c *= 0.80 + 0.30 * cloud + 0.16 * (weave - 0.5);
	c *= 1.0 - 0.30 * seam;
	c = mix(c, vec3(0.20, 0.155, 0.10), rim * 0.8);
	c *= 1.0 - 0.18 * smoothstep(0.72, 1.0, UV.y) * (0.5 + cloud); // 아래쪽은 튄 물에 젖어 짙다
	ALBEDO = c;
	ROUGHNESS = 0.93;
	SPECULAR = 0.12;
	BACKLIGHT = c * through * (1.0 - 0.55 * max(seam, rim));
	if (!FRONT_FACING) NORMAL = NORMAL; // 엔진이 뒷면의 법선을 뒤집는다
	if (review_mask > 0.5) { ALBEDO = vec3(0.0); ROUGHNESS = 1.0; METALLIC = 0.0; SPECULAR = 0.0; BACKLIGHT = vec3(0.0); EMISSION = rm_color(RM_STRUCTURE); }
}
