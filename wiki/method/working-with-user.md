---
title: 사용자와 Claude의 분업
kind: 결정
status: 지금
updated: 2026-12-29
sources:
  - CLAUDE.md "작업 방식 (사용자 선호)"
  - CLAUDE.md "커밋 / PR 규칙"
  - game/README.md "자가 점검 구조 (#25, Claude가 정한 결정)"
  - 'PR #34'
  - 사용자의 요청 2026-12-21 ("나는 하루에 두번, 오전 8시, 오후 7시에 결과물을 체크할거야")
---

# 사용자와 Claude의 분업

사용자는 화풍과 품질을 판정하고 참고 그림을 고르며, Claude는 구조와 기준, 스크립트, 굽기를 맡아 혼자 정해서 끝까지 만든다(CLAUDE.md, 사용자가 정함). 2026-12-21부터 사용자는 하루 두 번(한국 시간 08:00, 19:00) 결과를 점검하고, 그 사이에는 Claude가 자가 점검으로 스스로 판정하며 마일스톤을 진행한다. 병합은 사용자가 요청할 때만 한다.

## 사실과 결정

- **판정 (사용자가 정함):** 판정은 사용자가 그림이나 폰의 게임을 보고 내린다. 사용자는 느낌만 말하고, 해법은 Claude가 찾는다. Claude는 판정을 요청할 때 비교할 수 있는 그림을 함께 내놓는다.
- **Claude가 정한 것은 표시한다:** 문서에 "Claude가 정한 결정"이나 "제안"으로 적어서, 사용자가 나중에 골라 뒤집을 수 있게 한다.
- **싼 확인부터 한다:** 전체를 만들기 전에 물체 하나로 먼저 확인하고, 그림은 작은 배율로 먼저 굽는다.
- **점검 시각 (사용자가 정함):** 사용자는 08:00과 19:00에 결과를 본다. Claude는 그 전에 커밋과 푸시, 자가 점검 보고, 사전 릴리즈의 확인, PR 본문의 갱신을 마치고 보고를 보낸다.
- **사용자의 판정이 앞선다:** 점검 시각에 사용자가 판정하면, 그 판정을 지표와 평가자의 판정보다 앞에 둔다(`game/README.md` "자가 점검 구조").
- **병합 (사용자가 정함):** main에 직접 커밋하지 않고, 브랜치와 PR로 올린다. 병합은 사용자가 squash merge로 하거나, 사용자가 요청할 때만 Claude가 한다.

## 왜 그렇게 했나

- 사용자는 매번 점검하기 어렵다고 했다("이제 내가 매번 점검을 하기 어려워", 2026-12-21). 그래서 Claude가 스스로 시험할 수 있는 구조(자가 점검)를 만들고, 그 구조로 판정하며 진행한다.
- 다만 자가 점검의 지표는 사용자의 눈을 대신하지 못할 때가 있다([지표가 줄었는데 사용자는 나아진 것을 못 느꼈다](metric-vs-perception.md)). 그래서 점검 시각의 사용자 판정이 지표를 보정하는 기준이다([자연스러움을 찾는 방법](naturalness-method.md)).

## 세션을 나눠서 일하기 (2026-12-28)

사용자가 새 마일스톤 가운데 나란히 할 수 있는 둘을 골라, 하나는 하던 세션이 맡고 하나는 새 세션을 열라고 했다. 세션은 셋이 됐고, 같은 날 말 걸기의 대사와 음성을 맡는 넷째가 더해졌다. 나눈 기준은 Claude가 정했다: **같은 파일을 고치지 않고, 서로의 결과를 기다리지 않는 것**.

| 세션 | 브랜치 | 맡은 것 | 고치는 파일 |
|---|---|---|---|
| 원해 항해 | `claude/festive-ritchie-b0srf9` | 마일스톤 9 (#75~#80, #64), 폰의 속도 | `world.gd`, `boat_ride.gd`, `rowing.gd`, `fishing.gd`, `wake.gd`, `sea.gd`, `sailing.gd`, `sea_weather.gd`, `autopilot.gd`, `spray.gd`, `flock.gd`, `boat_sounds.gd`, `raidship.gd`, `pace.gd`, `bench.gd`, 물과 돛의 셰이더, `pipeline/terrain/offshore.py`, `pipeline/terrain/sea_climate.py`, `pipeline/sound/make_rain.py`, `pipeline/structures/raidship.py` |
| 상호 작용 | `claude/interact` | 마일스톤 7 (#65, #67~#69) | `interact.gd`, `furniture_use.gd`, `main.gd`의 버튼(`_use_ui` 둘레), 새로 만드는 동작과 화면의 파일 |
| 영주의 아내 | `claude/admiring-thompson-02p4va` | 영주의 아내의 모델 | `pipeline/people/`, `pipeline/body/`, `pipeline/characters/lady.json`, `pipeline/results/lady/`, `inputs/lady.md`, `skin.gdshader`, `hair.gdshaderinc`, `turn.gdshaderinc` |
| 말 걸기의 대사와 음성 | `claude/talk-voice` | 마일스톤 10 (#83~#86), 필요한 만큼의 마일스톤 8 | `talk.gd`, `talk_lines.gd`, `subtitle.gd`, `voice.gd`, `interact_ui.gd`, `data/talk.json`, `tools/make_talk.py`, `pipeline/sound/make_voice.py` |
| 미니맵 | `claude/minimap` | 마일스톤 11 (#89~#93) | 새로 만드는 `minimap.gd`와 지도를 굽는 스크립트, `sea_menu.gd`(원해 항해에서 넘겨받음) |
| 인터페이스 | `claude/interface` | 마일스톤 12 (#98~#103) | `main.gd`에서 화면을 만드는 부분(`_build_ui`, `_theme`, `_panel_style`, `_button`, `set_debug`, 알림과 조작 안내), `input.gd`, `settings_ui.gd`, 새로 만드는 화면과 저장의 파일. 미니맵이 끝나서 `minimap.gd`, `map_sheet.gd`, `sea_menu.gd`의 모습도 넘겨받음 |

- **대화의 몸짓과 입(#74, #85의 몸짓):** 사용자가 전담 세션에 맡기기로 했다(2026-12-28). 말 걸기 세션은 대사와 음성만 한다. 말하는 때는 `talk.gd`의 `lines.line()`(지금 줄과 말하는 사람)과 `voice.gd`의 소리에서 읽을 수 있다.
- **`talk.gd`와 `interact_ui.gd`:** 넷째 세션이 생긴 뒤로는 상호 작용 세션이 고치지 않는다.
- **미니맵 세션 (2026-12-28):** 사용자가 미니맵의 마일스톤과 세션을 새로 만들라고 했다. 원해 항해 세션은 12월 29일 아침의 폰용 판과 보고까지 하고 쉰다.
- **인터페이스 세션 (2026-12-29):** 사용자가 "게임의 메인 화면을 포함한 인터페이스 전반을 구축할 마일스톤을 만들고 전담 세션을 만들어줘"라고 했다. 원해 항해(마일스톤 9)와 미니맵(마일스톤 11)은 같은 날 끝나서 닫았다.
- **인터페이스와 다른 세션의 경계 (Claude가 정한 결정):** 말 걸기(#87)와 상호 작용(#88)의 PR이 병합될 때까지 인터페이스는 `interact_ui.gd`, `talk.gd`, `subtitle.gd`, `fight_ui.gd`를 고치지 않는다. 그동안 다른 세션은 설정 창에 줄을 더하는 것만 한다.
- **농장의 장수를 낮추는 기준은 원해 세션의 일이 아니다 (사용자가 정함, 2026-12-29).** 원해 세션이 고치자고 했다가 "그건 네가 할일이 아니야"라는 답을 들었다. 맡은 세션이 정해지지 않았으므로, 사용자가 시키기 전에는 고치지 않는다.
- **함께 고치게 되는 파일:** `testrun.gd`, `game/README.md`, `wiki/log.md`, `wiki/index.md`. 자기 시험의 함수와 자기 절에만 더하고, 부딪치면 두 쪽을 모두 남긴다. `wiki/index.md`는 `lint.py --index`로 다시 만든다.
- **`people.gd`:** 영주의 아내도 이 파일로 움직인다. 고쳐야 하면 가장 작게 고치고, 사용자에게 먼저 알린다.
- **배의 버튼:** 원해 항해가 `main.interact.add()`로 한 줄을 넣고, 보이는 모습은 상호 작용이 정한다.
- **음성 대사(마일스톤 8)를 고르지 않은 까닭:** 사용자의 목소리 견본을 기다리고, 사람에게 말을 거는 화면(#67, #69)이 먼저 있어야 한다.

## 관련된 쪽

- [자가 점검 구조](../game/review-harness.md)
- [독립 평가자](../game/blind-critics.md)
- [사용자의 판정과 거기서 배운 것](../hero/user-judgments.md)
