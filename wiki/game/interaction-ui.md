---
title: 상호 작용의 방식
kind: 방법
status: 지금
updated: 2026-12-27
sources:
  - 사용자의 말 (2026-12-27)
  - game/godot/scripts/furniture_use.gd
  - game/godot/scripts/main.gd (_use_ui)
  - game/design/interaction-options.jpg
  - '이슈 #65'
  - 아래 표의 웹 문서
---

# 상호 작용의 방식

사람이나 물건 근처에 가면 정해진 인터페이스로 상호 작용한다(사용자가 정함). 조사해 보니 우리 조건에는 **"무엇인지"는 물건 위에 작게 보이고, "누르는 것"은 오른손 엄지 옆의 버튼 하나로 모으는 방식**이 가장 맞다(Claude의 추천). 사용자가 아직 고르지 않았다.

사용자의 말(2026-12-27): "사람이나 물건 근처에 갔을 때 특정 인터페이스로 상호작용하게 할거고, 어떤 방식이 우리 환경에 적합할지 조사도 해야겠어."

## 우리의 조건

- 폰과 태블릿의 가로 화면이다. 왼손 엄지는 조이스틱을 밀고, 오른손 엄지는 화면의 오른쪽 절반을 끌어 카메라를 돌린다.
- 3인칭 카메라라서 물건의 자리가 화면에서 늘 움직인다.
- 풍경을 보고 있기만 해도 쉬게 되는 것이 목표라서, 화면에 떠 있는 것이 적어야 한다.
- 지금은 가구의 설 자리에 1.7 m 안으로 다가가면 오른쪽에 버튼(앉기, 눕기, 보기)이 뜬다. 가장 가까운 것 하나만 고른다.

## 자료에서 찾은 것

이 환경에서는 아래의 문서를 직접 열 수 없어서, 검색 결과가 옮겨 적은 부분만 읽었다. 문서의 전체 맥락은 확인하지 못했다.

| 찾은 것 | 출처 | 우리에게 뜻하는 것 |
|---|---|---|
| 자주 쓰는 것은 엄지 둘레에, 가끔 쓰는 것은 화면 위쪽에 둔다. 가운데는 비워 캐릭터를 보인다. 쓸 수 없는 버튼은 아예 없앤다 | [Apple의 게임 인터페이스 강연](https://developer.apple.com/videos/play/meet-with-apple/243/) | 버튼은 엄지 옆에, 가까이 갔을 때만 |
| 물건에 맞춰 하는 일이 바뀌는 버튼 하나와, 게임 속 물건에 뜨는 표시를 함께 쓴 사례 | [Game Developer, 조작 설계](https://www.gamedeveloper.com/design/a-user-centred-approach-to-control-design) | 추천하는 방식과 같다 |
| 폰으로 옮기며 조작을 늘리지 않고 "상호 작용" 버튼 하나를 따로 두었다 | [Game Developer, Dead Cells](https://www.gamedeveloper.com/design/porting-i-dead-cells-i-to-mobile-an-in-depth-breakdown) | 버튼은 하나로 모은다 |
| 화면을 끄는 것이 둘러보기인지 물건을 만지는 것인지 가르는 일이 가장 어려웠다 | [Game Developer, The Room](https://www.gamedeveloper.com/game-platforms/designing-better-controls-for-the-touchscreen-experience) | 물건을 직접 누르게 하면 카메라와 부딪친다 |
| 물건 가까이 가면 표시가 뜨고, 터치 기기에서는 표시를 직접 누른다. 같은 버튼을 쓰는 것이 여럿이면 카메라가 보는 쪽의 하나만 보인다 | [Roblox의 ProximityPrompt](https://create.roblox.com/docs/ui/proximity-prompts), [클래스 문서](https://create.roblox.com/docs/reference/engine/classes/ProximityPrompt) | 여럿일 때에는 보는 쪽의 하나만 고른다 |
| 상호 작용할 것에 가까이 가면 화면에 명령이 뜨고, 눌러서 줍는다 | [Game8, 원신의 조작](https://game8.co/games/Genshin-Impact/archives/297508) | 3인칭 게임을 하는 사람에게 익숙한 방식이다 |
| 누르는 자리는 48dp보다 크게 | [Android 접근성](https://support.google.com/accessibility/android/answer/7101858) | 아래의 크기 |
| 폰에서는 0.96 cm를 최소로 보고, 서로 띄운다 | [Game Accessibility Guidelines](https://gameaccessibilityguidelines.com/ensure-interactive-elements-virtual-controls-are-large-and-well-spaced-particularly-on-small-or-touch-screens/) | 아래의 크기 |
| 오래 누르기, 빠르게 거듭 누르기는 피하거나 다른 길을 준다 | [Xbox 접근성 107](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/107) | 한 번 누르면 되게 한다 |

**지금 버튼은 조금 작다.** 높이가 76단위라 S24+(3120 × 1440, 6.7인치)에서 약 7.5 mm다. 48dp(약 7.6 mm)에 거의 닿지만 9.6 mm에는 못 미친다. 98단위로 키우면 9.7 mm가 된다. (Claude의 계산)

## 방식의 견줌 (Claude의 판단)

![방식 셋을 게임 화면에 얹은 그림](../../game/design/interaction-options.jpg)

| 방식 | 얻는 것 | 잃는 것 |
|---|---|---|
| **가. 오른쪽 버튼만** (지금) | 화면이 가장 비어 있고, 엄지를 옮기지 않는다 | 무엇에 대한 버튼인지 글자로만 안다. 사람과 물건이 붙어 있으면 헷갈린다 |
| **나. 물건 위의 표시를 직접 누르기** | 무엇을 누르는지 가장 분명하다 | 엄지를 화면 가운데로 옮겨야 한다. 표시가 움직이고 얼굴이나 풍경을 가린다. 카메라를 돌리는 손과 부딪친다 |
| **다. 표시는 물건 위에, 버튼은 엄지 옆에** (추천) | 무엇인지 분명하고, 엄지를 옮기지 않는다. 할 일이 둘이면 버튼을 위로 하나 더 쌓는다 | 화면에 뜨는 것이 둘이다. 눈이 두 곳을 본다 |
| 라. 둥근 메뉴나 오래 누르기 | 할 일이 많아도 담긴다 | 배워야 하고, 오래 누르기를 피하라는 지침과 어긋난다. 우리는 한 번에 할 일이 둘을 넘지 않는다 |
| 마. 화면의 아무 물건이나 누르면 걸어가서 하기 | 다가가지 않아도 된다. landnam의 방식과 같다 | 조이스틱으로 걷는 재미와 겹치고, 카메라를 끄는 손과 부딪친다 |

"다"의 세부 (Claude의 제안):

- **고르는 규칙:** 닿는 거리 안에서 카메라가 보는 쪽에 가까운 것을 하나 고른다. 벽 너머의 것은 뺀다. 다른 것이 뚜렷이 더 나을 때에만 바꿔서, 둘 사이에서 깜박이지 않게 한다.
- **표시:** 이름만 작게 띄우고, 다가가면 서서히 나타난다. 표시를 직접 눌러도 같은 일을 한다.
- **버튼:** 할 일을 동사로 적는다. 많아도 둘까지다. 손을 뗄 때 실행해서, 잘못 누르면 밖으로 끌어 그만둘 수 있게 한다.
- **그만두기:** 조이스틱을 밀면 그만둔다. 지금 가구에서 쓰는 방법과 같다.

## 남은 문제

- 사용자가 방식을 고른다. 표시의 글자를 이름으로 할지 그림으로 할지도 함께 정한다.
- 사람과 무엇을 할 수 있게 할지 정해야 한다(#69). 그림의 "말 걸기"와 "함께 걷기"는 보기로 넣은 것이다.
- 태블릿에서는 엄지가 닿는 자리가 다르다. 만들 때 화면의 실제 크기로 자리를 정한다.

## 관련된 쪽

- [가구와 전리품](../world/furniture.md)
- [근해 낚시와 레이드 배](../world/fishing-and-raid.md)
- [화질 단계와 자동 해상도](quality-presets.md)
