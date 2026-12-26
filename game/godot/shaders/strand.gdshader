// 흘러내린 머리의 바깥 가장자리와 잔머리. 해상도를 절반으로 그리는 폰에서, 뚫고 막는 두 값만으로는 잔머리가 각진 조각으로 보였다. 이 부분만 뒤의 그림과 섞는다
shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx, shadows_disabled, blend_mix, depth_draw_never;

#define SOFT
#include "res://shaders/hair.gdshaderinc"
