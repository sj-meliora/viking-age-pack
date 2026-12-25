// 식구의 머리카락 (#44, #55). 양면으로 그리는 얇은 다발이라 빛을 등진 쪽이 새까만 판으로 보였다. 머리카락은 빛이 사이로 새어 들므로,
// 볕을 넓게 번지게 하고 뒤에서 든 볕도 조금 비친다. 그림자 지도를 읽지 않는 까닭과 방법은 skin.gdshader와 같다.
shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx, shadows_disabled;

#include "res://shaders/hair.gdshaderinc"
