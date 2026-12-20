// 흐린 하늘. 엔진의 ProceduralSkyMaterial과 같은 식(하늘과 땅의 색 사이를 높이각으로 섞고, 구름의 색을 더한다)에
// 하나를 더했다: 눈에 보이는 하늘(view_energy)과, 땅과 집을 비추는 하늘의 빛(반사와 주변광을 만드는 큐브맵)을
// 따로 정한다.
// - ProceduralSkyMaterial 그대로는 구름의 색이 하늘의 색 위에 더해져서, 지평선 가까이가 sRGB 240이 넘게 하얗게
//   날아갔다(참고 그림의 하늘은 205~220). 하늘을 통째로 어둡게 하면 땅과 집, 주인공도 그만큼 어두워진다.
//   이 엔진은 주변광을 하늘에서만 받으면(ambient_light_sky_contribution = 1) ambient_light_energy를 쓰지 않아서,
//   그 값으로 되돌릴 수도 없었다.
// - 그래서 큐브맵을 그릴 때(AT_CUBEMAP_PASS)는 지금까지와 같은 밝기로 두고, 눈에 보이는 하늘만 어둡게 그린다.
//   (Claude가 정한 결정, game/README.md)
shader_type sky;
render_mode use_debanding;

uniform vec4 sky_top_color : source_color = vec4(0.385, 0.454, 0.55, 1.0);
uniform vec4 sky_horizon_color : source_color = vec4(0.646, 0.656, 0.67, 1.0);
uniform float sky_curve : hint_range(0, 1) = 0.15;
uniform sampler2D sky_cover : filter_linear, source_color, hint_default_black;
uniform vec4 sky_cover_modulate : source_color = vec4(1.0);
uniform vec4 ground_bottom_color : source_color = vec4(0.2, 0.169, 0.133, 1.0);
uniform vec4 ground_horizon_color : source_color = vec4(0.646, 0.656, 0.67, 1.0);
uniform float ground_curve : hint_range(0, 1) = 0.02;
// 눈에 보이는 하늘의 밝기 (큐브맵은 1)
uniform float view_energy = 1.0;

void sky() {
	float v_angle = acos(clamp(EYEDIR.y, -1.0, 1.0));
	float c = 1.0 - v_angle / (PI * 0.5);
	vec3 col_sky = mix(sky_horizon_color.rgb, sky_top_color.rgb, clamp(1.0 - pow(1.0 - c, 1.0 / sky_curve), 0.0, 1.0));
	vec4 cover = texture(sky_cover, SKY_COORDS);
	col_sky += cover.rgb * sky_cover_modulate.rgb * cover.a * sky_cover_modulate.a;

	c = (v_angle - PI * 0.5) / (PI * 0.5);
	vec3 ground = mix(ground_horizon_color.rgb, ground_bottom_color.rgb, clamp(1.0 - pow(1.0 - c, 1.0 / ground_curve), 0.0, 1.0));

	vec3 col = mix(ground, col_sky, step(0.0, EYEDIR.y));
	if (!AT_CUBEMAP_PASS) {
		col *= view_energy;
	}
	COLOR = col;
}
