// 점검 구조(game/godot/tools/review.py)가 쓰는 가림 그림. 전역 값 review_mask가 1이면, 셰이더마다 자기 겉면의 종류를
// 정해 둔 색으로 칠한다. 시험 실행기(scripts/testrun.gd의 _mask_begin)가 빛과 안개, 화면 효과를 끄고 노출을 1로 두므로
// EMISSION으로 준 색이 그대로 화면에 나온다. 색은 sRGB의 0, 128, 255만으로 짜서 읽기 쉽다.
// 종류와 색의 표는 tools/review.py의 CLASSES와 같아야 한다. 게임에서는 review_mask가 늘 0이라서 칠하지 않는다.
// (Claude가 정한 결정, game/README.md의 "자가 점검 구조")
global uniform float review_mask;

const int RM_OTHER = 0;
const int RM_SKY = 1;
const int RM_CLOUD = 2;
const int RM_WATER = 3;
const int RM_CLIFF = 4;      // 먼 벽의 맨바위
const int RM_HEATH = 5;      // 먼 비탈의 풀과 히스
const int RM_FAR_FOREST = 6; // 먼 땅에 칠한 숲
const int RM_FOREST = 7;     // 숲의 나무(먼 나무의 그림)
const int RM_SNOW = 8;
const int RM_WATERFALL = 9;
const int RM_SHORE = 10;     // 먼 물가의 젖은 띠
const int RM_GROUND = 11;    // 가까운 땅(풀밭의 바닥, 마당, 흙, 숲의 바닥)
const int RM_NEAR_ROCK = 12; // 가까운 땅의 바위
const int RM_GRAVEL = 13;    // 자갈 해변
const int RM_GRASS = 14;     // 풀잎
const int RM_ROCKS = 15;     // 놓아 둔 바위
const int RM_STRUCTURE = 16; // 집, 가구, 나무 울타리
const int RM_HERO = 17;

// sRGB 128의 선형 값
const float RM_H = 0.21586;

vec3 rm_color(int c) {
	if (c == RM_SKY) return vec3(0.0, 0.0, 1.0);
	if (c == RM_CLOUD) return vec3(RM_H, RM_H, 1.0);
	if (c == RM_WATER) return vec3(0.0, 1.0, 1.0);
	if (c == RM_CLIFF) return vec3(RM_H, RM_H, RM_H);
	if (c == RM_HEATH) return vec3(RM_H, RM_H, 0.0);
	if (c == RM_FAR_FOREST) return vec3(0.0, RM_H, 0.0);
	if (c == RM_FOREST) return vec3(0.0, 1.0, 0.0);
	if (c == RM_SNOW) return vec3(1.0, 1.0, 1.0);
	if (c == RM_WATERFALL) return vec3(0.0, RM_H, 1.0);
	if (c == RM_SHORE) return vec3(RM_H, 0.0, RM_H);
	if (c == RM_GROUND) return vec3(1.0, 1.0, 0.0);
	if (c == RM_NEAR_ROCK) return vec3(1.0, RM_H, 0.0);
	if (c == RM_GRAVEL) return vec3(RM_H, 0.0, 0.0);
	if (c == RM_GRASS) return vec3(RM_H, 1.0, 0.0);
	if (c == RM_ROCKS) return vec3(1.0, RM_H, RM_H);
	if (c == RM_STRUCTURE) return vec3(1.0, 0.0, 1.0);
	if (c == RM_HERO) return vec3(1.0, 0.0, 0.0);
	return vec3(0.0);
}
