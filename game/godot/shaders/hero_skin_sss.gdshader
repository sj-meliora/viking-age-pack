// 화질 "높음"에서만 쓴다: 살의 빛 번짐을 켠다
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx, sss_mode_skin;

#define SSS
#include "res://shaders/hero_skin.gdshaderinc"
