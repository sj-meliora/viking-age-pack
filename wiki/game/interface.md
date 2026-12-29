---
title: 화면의 흐름과 모습
kind: 방법
status: 지금
updated: 2026-12-29
sources:
  - '이슈 #98'
  - game/design/ui_options.cjs
  - game/godot/scripts/testrun.gd (_uifilm)
  - game/godot/scripts/main.gd (_build_ui)
  - 아래 표의 웹 문서
---

# 화면의 흐름과 모습

메인 화면과 놀이 화면의 시안을 세 가지씩 실제 게임 화면 위에 그렸다. **사용자가 아직 고르지 않았다.** 메인은 "나"를, 놀이는 "나"를 바탕으로 가만히 있으면 "가"처럼 비우는 것을 Claude가 추천한다.

## 화면의 목록과 흐름 (Claude의 제안)

![화면의 목록과 흐름](../../game/design/ui-flow.jpg)

- **지금 있는 것:** 놀이, 미니맵, 확대 지도와 물음 창, 설정 창, 디버그의 버튼, 재기의 결과 창, 할 일의 버튼, 짧은 알림, 켠 뒤 9초 동안 보이는 조작 안내.
- **빠진 것:** 메인 화면, 일시정지, 다른 앱으로 넘어갈 때 멈추기, 저장.
- **오른쪽 위의 버튼은 하나로 줄인다.** 지금은 "설정"과 "디버그"가 늘 떠 있다. 일시정지 버튼 하나만 두고, 설정과 디버그는 그 안에서 연다.

## 시안

![메인 화면의 시안 셋](../../game/design/ui-title-options.jpg)

| 메인 | 얻는 것 | 잃는 것 |
|---|---|---|
| 가. 풍경만 | 풍경이 온전히 보이고, 한 번 누르면 시작한다 | "새로 시작"과 "끝내기"를 설정 안에서 찾아야 한다 |
| **나. 글자 차림표** (추천) | 할 일이 모두 보이고, 해와 주인공은 가리지 않는다. 뒤가 밝은 계절이어도 그늘 덕분에 읽힌다 | 화면의 오른쪽 3분의 1이 어두워진다 |
| 다. 나무 간판 | 확대 지도와 한 벌이고 바이킹 느낌이 가장 강하다 | 풍경을 가장 많이 가린다 |

![놀이 가](../../game/design/ui-play-a.jpg)
![놀이 나](../../game/design/ui-play-b.jpg)
![놀이 다](../../game/design/ui-play-c.jpg)

| 놀이 | 얻는 것 | 잃는 것 |
|---|---|---|
| 가. 비우기 | 가만히 있으면 거의 풍경뿐이다 | 바탕이 없는 글자는 잎과 눈 위에서 잘 안 읽힌다. 조이스틱의 자리를 처음에는 모른다 |
| **나. 옅게 남기기** (추천) | 어디서나 읽힌다. 사용자가 폰에서 써 온 할 일의 버튼과 같은 모양이다 | 조이스틱과 버튼이 늘 떠 있다. 바이킹 느낌은 약하다 |
| 다. 나무와 뼈 | 가장 잘 읽히고, 지도의 패와 한 벌이다 | 색이 짙어서 풍경보다 먼저 눈에 들어온다 |

추천은 "나"의 버튼을 쓰되, 몇 초 동안 만지지 않으면 조이스틱과 일시정지 버튼이 "가"처럼 천천히 사라지는 것이다. 사라진 모습의 움직임은 아직 만들지 않았다.

**눈밭에서 본 것:** 위에서부터 가, 나, 다이다. 지금의 흰 조이스틱은 눈 위에서 거의 보이지 않는다. 무엇을 고르든 어두운 테두리가 필요하다(#99).

![눈밭 위의 셋](../../game/design/ui-snow.jpg)

## 자료에서 찾은 것

검색 결과가 옮겨 적은 부분만 읽었다. 폰 게임의 메인 화면을 직접 견준 자료는 찾지 못했다.

| 찾은 것 | 출처 | 우리에게 뜻하는 것 |
|---|---|---|
| 알토의 오디세이는 시작 화면에서 쉬는 모드로 들어가고, 그 모드에는 점수와 동전이 없다. 앞 작품의 같은 모드는 화면의 표시도 없앴다 | [App Store](https://apps.apple.com/app/1182456409), [iDownloadBlog](https://www.idownloadblog.com/2016/06/02/altos-adventure-zen-mode/) | 쉬는 게임은 화면을 비운다 |
| 스카이는 폰에서 화면의 오른쪽 위를 누르면 톱니 아이콘이 나타나고, 그것을 눌러 차림표를 연다 | [thatgamecompany 도움말](https://thatgamecompany.helpshift.com/hc/en/13-sky-beta/faq/401-how-do-i-access-the-utility-settings-menu-how-do-i-change-my-game-settings/) | 평소에 숨긴 버튼의 앞선 예다 |
| 고스트 오브 쓰시마는 필요할 때에만 정보를 띄운다 | [Twinfinite](https://twinfinite.net/features/things-know-before-starting-ghost-of-tsushima/4) | 할 일의 버튼은 가까이 갔을 때에만 뜬다. 지금과 같다 |
| 원신은 설정에서 화면의 표시를 숨길 수 있다 | [Sportskeeda](https://www.sportskeeda.com/esports/how-hide-ui-genshin-impact) | 숨기는 설정을 따로 두는 방법도 있다 |
| 앱이 뒤로 가면 놀이와 소리를 함께 멈추고, 돌아와도 사용자가 누를 때까지 기다린다 (2011년의 글) | [Android 개발자 블로그](https://android-developers.googleblog.com/2011/11/making-android-games-that-play-nice.html?hl=en) | 돌아오면 일시정지 화면을 보인다 (#102) |

## 남은 문제

- 사용자가 메인과 놀이의 모습, 게임의 이름을 고른다. 시안의 "피요르드의 집"은 자리를 보이려는 임시 이름이다.
- 글꼴은 시안에서 고운바탕(이름)과 IBM Plex Sans KR(버튼)을 썼다. 둘 다 SIL OFL 1.1이다. 게임에 넣을 글꼴은 #99에서 정하고, 저장소에는 아직 넣지 않았다.
- 카메라 구멍과 둥근 모서리는 시안에 그리지 않았다(#101).

## 관련된 쪽

- [미니맵](minimap.md), [상호 작용의 방식](interaction-ui.md), [사용자와 Claude의 분업](../method/working-with-user.md)
