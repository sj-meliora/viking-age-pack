# CLAUDE.md

이 파일은 이 repo에서 작업하는 Claude를 위한 안내서다.

## 프로젝트 목적

바이킹 시대를 배경으로 한 로우폴리 3D 에셋 묶음을 만드는 repo다. 제품에 쓸 수 있는 수준을 목표로 한다. 목적과 화풍의 기준, 계획은 [`README.md`](README.md)에 있다.

## 기준 문서와 폴더

- [`README.md`](README.md): 목적, 화풍의 기준, 계획, 아직 정하지 않은 것. 사용자가 확정한 내용과 Claude가 제안만 한 내용을 구분해서 적는다.
- [`references/`](references): 화풍의 기준으로 삼는 참고 그림. 사용자가 골라서 넣는다. 규칙은 [`references/README.md`](references/README.md)에 있다.
- [`inputs/`](inputs): 3D 모델을 생성하는 도구에 넣는 입력 그림과, 그 그림을 만드는 프롬프트. 내용은 [`inputs/README.md`](inputs/README.md)에 있다.
- [`tests/`](tests): 생성 도구를 시험한 기록. Meshy의 시험 결과는 [`tests/meshy/README.md`](tests/meshy/README.md)에 있다. Blender의 스크립트만으로 처음부터 만든 시험은 [`tests/blender-scratch/README.md`](tests/blender-scratch/README.md)에 있다.

- [`pipeline/`](pipeline): 입력 그림에서 모델을 만드는 Blender 스크립트와 인물별 설정, 단계별 결과. 쓰는 법과 평가 방법은 [`pipeline/README.md`](pipeline/README.md)에 있다. 구조물(롱하우스)과 레이드 배를 만드는 스크립트는 [`pipeline/structures/`](pipeline/structures)에 있다. 게임의 배경인 피요르드의 땅을 굽는 스크립트는 [`pipeline/terrain/`](pipeline/terrain)에 있고, 실제 피요르드의 높이 자료로 벽을 재는 스크립트는 [`pipeline/terrain/glacial/`](pipeline/terrain/glacial)에 있다.
- [`pipeline/vegetation/`](pipeline/vegetation): 피요르드의 비탈에 심는 나무(소나무, 가문비나무, 자작나무)의 GLB와 먼 나무의 그림(임포스터 아틀라스)을 만드는 스크립트. 쓰는 법과 결과는 [`pipeline/vegetation/README.md`](pipeline/vegetation/README.md)에 있다.
- [`pipeline/crew/`](pipeline/crew): 레이드 배에서 노 젓는 사람의 가벼운 모델과, 그림에 구워 둔 동작을 만드는 스크립트. 쓰는 법은 [`pipeline/crew/README.md`](pipeline/crew/README.md)에 있고, 배와 함께 게임용 결과는 [`pipeline/results/raid/`](pipeline/results/raid)에 있다.
- [`pipeline/animals/`](pipeline/animals): 우리의 돼지와 방목지의 양의 모델, 뼈대, 텍스처, 동작을 만드는 스크립트. 쓰는 법과 방법은 [`pipeline/animals/README.md`](pipeline/animals/README.md)에 있다.
- [`pipeline/people/`](pipeline/people): 식구(아내)의 몸, 머리카락, 옷, 뼈대, 동작을 입력 그림에서 만드는 스크립트. 쓰는 법과 방법은 [`pipeline/people/README.md`](pipeline/people/README.md)에 있고, 게임용 결과는 [`pipeline/results/wife/`](pipeline/results/wife)에 있다. 영주의 아내의 게임용 결과와 비교 그림은 [`pipeline/results/lady/`](pipeline/results/lady)에 있다. 얼굴을 도는 영상에 장마다 맞추고 채점하는 스크립트는 [`pipeline/people/turn/`](pipeline/people/turn)에 있다.
- [`game/design/`](game/design): 화면의 시안과 그것을 그리는 스크립트. 게임의 로고의 원본과 출처는 [`game/design/logo/`](game/design/logo)에 있다.
- [`pipeline/ui/`](pipeline/ui): 게임의 확대 지도의 테두리와 원해의 항해 지도, 표시자의 아이콘을 그리는 스크립트. 결과는 [`pipeline/results/ui/`](pipeline/results/ui)에 있다.
- [`pipeline/people/`](pipeline/people): 식구(아내)의 몸, 머리카락, 옷, 뼈대, 동작을 입력 그림에서 만드는 스크립트. 쓰는 법과 방법은 [`pipeline/people/README.md`](pipeline/people/README.md)에 있고, 게임용 결과는 [`pipeline/results/wife/`](pipeline/results/wife)에 있다. 영주의 아내의 게임용 결과와 비교 그림은 [`pipeline/results/lady/`](pipeline/results/lady)에 있다. 사용자의 승인을 기다리는 얼굴 후보의 재료는 [`pipeline/results/lady/candidate/`](pipeline/results/lady/candidate)에 있고, 게임에는 들어가지 않는다. 얼굴을 도는 영상에 장마다 맞추고 채점하는 스크립트는 [`pipeline/people/turn/`](pipeline/people/turn)에 있다.
- [`pipeline/body/`](pipeline/body): 인물의 몸을 세 장의 그림(앞, 옆, 뒤)과 다시 쓰는 머리에서 새로 만드는 스크립트. 농부 아내의 스크립트(`pipeline/people/`)를 쓰지 않고 새로 썼다. 원칙과 단계, 게임의 조건은 [`pipeline/body/README.md`](pipeline/body/README.md)에 있다.
- [`pipeline/sound/`](pipeline/sound): 게임의 바람, 물, 불의 소리를 실제 녹음을 다듬어 만드는 스크립트와, 만든 소리가 무엇으로 들리는지 확인하는 스크립트. 쓰는 법은 [`pipeline/sound/README.md`](pipeline/sound/README.md)에 있다.
- [`game/`](game): 주인공이 롱하우스가 있는 마당을 걷고 뛰는 안드로이드 시험용 게임(Godot 4.8). 에셋 묶음의 시험장이기도 하다. 조작, 화질, 배경과 빛, 빌드와 릴리즈는 [`game/README.md`](game/README.md)에 있다. APK는 [`.github/workflows/hero-walk-android.yml`](.github/workflows/hero-walk-android.yml)이 만든다. 게임을 이 환경에서 굽고 재서 스스로 판정하는 자가 점검의 기준선은 [`game/review/`](game/review)에 있고, 쓰는 법은 [`game/README.md`](game/README.md)의 "자가 점검 구조"에 있다. 폰과 같은 조건(0.5배+FSR1)으로 굽고 물의 흔들림을 재는 도구는 [`game/review/phone/`](game/review/phone)에 있다.

- [`wiki/`](wiki): 작업하면서 얻은 지식을 모은 위키(Karpathy의 LLM Wiki 패턴). 깨달음과 개선 거리(`insights/`), 주인공(`hero/`), 세계(`world/`), 게임(`game/`), 일하는 방법(`method/`)으로 나눈다. 규칙은 [`wiki/README.md`](wiki/README.md)에 있다.

폴더를 새로 만들면 이 목록에 추가한다.

## 위키를 쓰는 법

- **일을 시작하기 전에** [`wiki/index.md`](wiki/index.md)를 읽고, 하려는 일과 관련된 쪽을 먼저 읽는다. 특히 [`wiki/method/`](wiki/method)의 쪽(자연스러움을 찾는 방법, 지표와 지각의 교훈, 분업)을 따른다.
- **일을 고를 때에는** [`wiki/insights/improvements.md`](wiki/insights/improvements.md)(개선 거리)의 위에서부터 고른다. 사용자가 시킨 일이 있으면 그것이 먼저다.
- **일을 마치면** 새로 안 것(원인, 잰 값, 결정, 사용자의 판정, 버린 방법)을 해당 쪽에 적고, [`wiki/log.md`](wiki/log.md)에 한 줄을 덧붙인다. 쪽을 새로 만들면 폴더의 `README.md`에도 넣는다.
- **이슈 하나가 끝나거나 사용자의 판정이 모이면** [`wiki/README.md`](wiki/README.md)의 "개선"과 "깨달음" 절차를 한다. 바뀐 깨달음은 보고에 한두 문장으로 전한다.
- **고친 뒤에는** `python3 wiki/lint.py --index`로 목록을 다시 만들고, 오류가 0인지 확인한다.
- 위키는 원본 자료(repo의 문서, 커밋, PR, 이슈)를 고치지 않고 가리킨다. 둘이 어긋나면 원본 자료를 먼저 확인한다.

## 환경

- 이 repo는 사용자의 개인 취미 프로젝트다.
- 회사 코드와 사내 민감 자료는 올리지 않는다.
- 만든 에셋은 이 저장소의 시험용 게임([`game/`](game))에 넣어서 폰 화면에서 확인한다. (사용자가 landnam 대신 이 저장소의 게임을 쓰자고 했다.)

## 작업 방식 (사용자 선호)

- **분업**: 사용자는 화풍과 품질을 판정하고, 참고 그림을 고르며, 생성 도구(Meshy)를 직접 돌린다. Claude는 repo의 구조와 기준, 스크립트, Blender에서 하는 손질과 굽기를 주도한다. Claude가 맡은 일은 혼자 정해서 끝까지 만들고, 필요한 파일도 직접 만든다.
- **Claude가 정한 결정은 표시한다.** 문서에 "Claude가 정한 결정"이나 "제안"으로 적어서, 사용자가 나중에 골라서 뒤집을 수 있게 한다.
- **판정은 사용자가 그림을 보고 내린다.** Claude는 판정을 요청할 때 비교할 수 있는 그림을 함께 내놓는다. 사용자는 느낌만 말하고, 해법은 Claude가 찾는다.
- **싼 확인부터 한다.** 전체를 만들기 전에 물체 하나로 먼저 확인하고, 그림은 작은 배율로 먼저 굽는다.
- 참고 그림은 기준일 뿐이다. 그림을 그대로 에셋으로 쓰지 않고, 그림 속의 배치도 따르지 않는다.

## 파일을 올릴 때의 규칙

- 다른 사람이 만든 에셋이나 생성 도구의 결과물을 올릴 때에는, 출처와 사용 조건을 같은 폴더의 문서에 적는다.
- 용량이 큰 파일의 관리 방법(Git LFS)은 아직 정하지 않았다. 정하기 전까지는 한 파일이 50 MB를 넘으면 올리지 않고 사용자에게 알린다. (Claude가 정한 결정)

## 커밋 / PR 규칙

- **main에 직접 커밋하지 않는다.** 모든 변경은 브랜치를 만들어 PR로 올린다. (repo를 만든 첫 커밋만 예외였다.)
- 작업 브랜치에는 PR의 병합을 기다리지 않고 이어서 커밋하고 푸시해도 된다.
- 브랜치 이름은 `claude/<작업-주제>` 형식으로 쓴다. (예: `claude/setup`)
- 커밋 메시지와 PR 제목은 `type(scope): 한국어 요약` 형식으로 쓴다.
  - type: `docs`(문서·기준), `feat`(에셋·스크립트 추가), `fix`(오류 수정), `chore`(설정·정리)
  - scope는 선택이며, 바뀐 영역을 짧게 적는다. (예: `feat(farm): ...`, `docs(references): ...`)
- PR 본문에는 요약과 변경 사항을 적는다. 작업 중에는 Draft로 열고, 완료되면 Ready for review로 바꾼다.
- 병합은 사용자가 squash merge로 한다. Claude는 병합하지 않는다.
