---
title: 미니맵
kind: 방법
status: 지금
updated: 2026-12-28
sources:
  - 사용자의 말 (2026-12-28)
  - pipeline/terrain/minimap.py
  - game/design/minimap_options.py
  - game/design/minimap-options.jpg
  - game/godot/scripts/testrun.gd (_minimap, _debugui)
  - game/godot/scripts/main.gd (set_debug)
  - '이슈 #89'
  - '이슈 #90'
  - 아래 표의 웹 문서
---

# 미니맵

미니맵의 방식은 아직 정하지 않았다. Claude는 시안 셋을 그려 "나. 북쪽이 위로 고정된 지도"를 추천했고, 사용자가 고르기를 기다린다. 지도 그림은 방식과 상관없이 쓰므로 먼저 구웠다.

사용자가 2026-12-28에 미니맵의 마일스톤과 세션을 만들라고 했다. 이슈의 내용과 순서는 Claude의 제안이다.

## 자료에서 찾은 것

검색 결과가 옮겨 적은 부분만 읽었다. 문서의 전체 맥락은 확인하지 못했다. 실험은 대부분 작고, 게임이 아닌 길 찾기에서 한 것이다.

| 찾은 것 | 출처 | 우리에게 뜻하는 것 |
|---|---|---|
| 보는 쪽이 위로 도는 지도는 곧은 길을 따라갈 때, 고정된 지도는 넓은 곳을 여러 번 오갈 때 알맞다 | [Game Developer, 미니맵의 회전](https://gamedeveloper.com/design/minimap-rotation) | 우리는 같은 농장과 어장을 되풀이해 다닌다 |
| 도는 지도는 내 자리를 더 빨리 찾게 한다 | [CMS 2023의 연구](https://openaccess-api.cms-conferences.org/articles/download/978-1-964867-71-7_8) | 고정하면 잃는 것이다. 보는 쪽을 부채꼴로 그려 메운다 |
| 화면 아래의 두 귀퉁이는 조작이 쓰므로 중요한 것을 두지 않는다 | [Roblox의 화면 지침](https://create.roblox.com/docs/ui/cross-platform-design) | 위쪽에 둔다 |
| 방위 띠가 몰입을 덜 깬다는 의견과, 띠만으로는 길을 잃어 지도를 자꾸 연다는 의견이 갈린다 | [Galaxus](https://www.galaxus.ch/en/page/the-minimap-has-got-to-go-30543), [GOG 게시판](https://gog.com/forum/general/minimap_or_smart_compass_which_do_you_prefer/page1) | 의견일 뿐 잰 것은 아니다. 사용자가 고를 일이다 |

## 다른 오픈월드 게임의 방식 (2026-12-28)

사용자가 "다른 게임은 어떻게 하지? Gta6 은? 어쌔신 크리드는?"이라고 물었다. 이 환경에서는 문서를 직접 열 수 없어서 검색 결과가 옮긴 부분만 읽었다. GTA 6의 자료는 공략 사이트뿐이고 서로 어긋나는 곳이 있다. 락스타의 문서는 찾지 못했다.

| 게임 | 방식 | 출처 |
|---|---|---|
| GTA 6 | 아래쪽의 모서리가 둥근 네모(동그라미라고 적은 곳도 있다). 걸을 때에는 대체로 숨고, 차가 움직이거나 건물에 들어가면 나타난다. 설정은 미니맵만 때맞춰, 미니맵과 방위를 때맞춰, 늘 켜기 | [GTA 6 위키](https://www.gta6resources.com/wiki/map-icons), [길 찾기 설정 안내](https://www.ofzenandcomputing.com/gta-6-navigation-experience-explained-all-minimap-options/) |
| 레드 데드 리뎀션 2 | 미니맵이 처음 값이고, 크게, 방위만, 끄기로 바꾼다 | [VGR](https://vgr.com/?p=28796), [GameSpot](https://www.gamespot.com/articles/here-are-red-dead-redemption-2s-hud-options/1100-6461911/) |
| 어쌔신 크리드 | 오리진부터 미니맵을 없애고 화면 위의 방위 띠를 쓴다. 유비소프트는 몰입 때문이라고 했다. 섀도우스도 방위 띠다 | [PC Gamer](https://www.pcgamer.com/au/far-cry-5-and-assassins-creed-origins-are-both-dumping-the-mini-map), [섀도우스 게시판](https://steamcommunity.com/app/3159330/discussions/0/686368930031214604/) |
| 위쳐 3 | 미니맵이 늘 돈다. 북쪽을 고정하고 싶다는 불평이 있다 | [GOG 게시판](https://www.gog.com/forum/the_witcher_3_wild_hunt/how_to_remove_the_white_dot_trail_how_to_prevent_tthe_minimap_from_rotating) |
| 원신 (폰) | 도는 것과 북쪽 고정을 설정에서 고른다 | [원신 위키](https://genshin-impact.fandom.com/wiki/Settings) |

**우리에게 뜻하는 것 (Claude의 판단):** 모양보다 "언제 보이는가"가 요즘 게임의 차이다. GTA 6의 방식이 풍경을 보며 쉬는 우리 게임에 맞는다. 농장을 걸을 때에는 숨기고 배를 타면 보이게 하면, 풍경을 비우면서 바위를 피하는 데 쓸 수 있다. 어쌔신 크리드의 띠는 찾아갈 목표가 많은 게임에 맞고, 우리는 바위와 얕은 물의 모양이 필요하다. 도는 방식과 고정은 원신처럼 바꿀 수 있게 해서 폰에서 견주게 한다. 사용자의 답을 기다린다.

## 방식의 견줌 (Claude의 판단)

![후보 셋을 집과 원해의 화면에 얹은 그림](../../game/design/minimap-options.jpg)

![가와 나의 지도를 크게 자른 그림](../../game/design/minimap-options-near.jpg)

| 방식 | 얻는 것 | 잃는 것 |
|---|---|---|
| 가. 보는 쪽이 위로 도는 지도 | 화면과 방향이 늘 같아 바로 읽힌다 | 카메라를 돌릴 때마다 지도 전체가 돈다. 귀퉁이가 늘 움직이고, 울타리 같은 가는 선이 자글거릴 수 있다 |
| **나. 북쪽이 위로 고정된 지도** (추천) | 지도가 가만히 있어 눈에 덜 거슬리고, 장소의 자리가 외워진다. 원해 메뉴의 지도와 방향이 같다 | 남쪽을 볼 때 좌우를 머릿속에서 뒤집어야 한다 |
| 다. 방위 띠만 | 풍경을 가장 적게 가린다 | 거리와 땅의 모양을 모른다. 원해에서 섬과 얕은 물을 피할 때에는 메뉴를 열어야 한다 |

"나"를 추천한 까닭은 사용자가 화면의 떨림과 깜박임에 예민하기 때문이다([깜박임과 떨림](flicker.md)). 도는 지도가 실제로 자글거리는지는 재지 않았다.

자리는 왼쪽 위다. 시안에서는 상태 글자의 아래였는데, 사용자가 상태 글자와 흰 버튼들은 디버그용이니 따로 접는 메뉴를 두라고 했다(2026-12-28). 오른쪽 위의 "디버그" 버튼으로 펴고 접으며, 처음에는 접혀 있고 고른 것을 기억한다(`main.gd`의 `set_debug`, `--test=debugui`). 재기를 하는 동안에는 남은 시간이 보이도록 펴진다. 원해에서는 지금의 "메뉴" 버튼이 있는 자리라서, 미니맵을 누르면 메뉴가 열리게 하면 버튼을 없앨 수 있다.

## 지도 그림 (#90, Claude가 정한 결정)

- **게임의 자료로 굽는다.** `pipeline/terrain/minimap.py`가 땅의 높이와 칠, 개울, 길, 밭, 울타리, 건물을 게임이 읽는 파일에서 읽는다. 땅이나 농장을 다시 구우면 이것도 다시 굽는다.
- **겨울의 그림을 따로 둔다.** 눈 덮인 땅 위에 여름의 지도가 뜨면 어색하다.
- **어긋남은 0.6 m 아래다.** `--test=minimap`이 롱하우스, 창고, 우물, 다리, 물가 다섯 곳, 개울 두 곳을 게임의 물건과 땅의 높이에서 찾아 그림의 색과 견준다. 가장 큰 것은 창고의 0.53 m다. 그림의 범위를 일부러 1.5 m 밀면 여섯 곳이 실패한다.

**시험을 만들 때 배운 것:** 처음에는 개울을 "그 줄에서 땅이 가장 낮은 곳"으로 찾아서 15 m가 어긋난다고 나왔다. 농장의 개울은 둑보다 낮지 않은 곳이 있다. 지도가 아니라 시험이 틀린 것이어서, 게임이 그리는 물의 메시에서 찾게 바꿨다.

## 남은 문제

- 방식을 사용자가 골라야 한다(#89). 그 뒤에 집(#91), 원해(#92)의 차례로 만든다.
- 폰에서 크기(지름 약 18 mm)와 자리가 알맞은지는 만든 뒤에 사용자의 판정이 필요하다.

## 관련된 쪽

- [상호 작용의 방식](interaction-ui.md), [배의 빠르기와 자동 항해](boat-speed-autopilot.md), [원해](../world/open-sea.md)
