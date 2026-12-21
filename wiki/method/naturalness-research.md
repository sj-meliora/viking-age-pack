---
title: 자연스러움에 관한 조사 자료
kind: 자료
status: 지금
updated: 2026-12-22
sources:
  - 하위 에이전트의 웹 조사 2026-12-22 (원문은 아래의 각 주소)
---

# 자연스러움에 관한 조사 자료

[자연스러움을 찾는 방법](naturalness-method.md)을 정하려고 2026-12-22에 웹에서 찾은 자료를 정리한 쪽이다. 사람의 눈을 본뜬 지표, 기준 그림을 만드는 법, 관찰자 한 명으로 판정을 모으는 법, 움직임과 지형의 자연스러움, AI 평가자의 한계를 다룬다. arxiv.org와 NVIDIA의 일부 주소는 이 환경에서 열리지 않아 검색 결과의 요약으로 읽었으므로, 그 내용은 원문으로 다시 확인해야 한다.

## 사람의 눈을 본뜬 지표

- **ColorVideoVDP (`pip install cvvdp`):** 기준 영상과 시험 영상을 견줘, 그 차이가 사람 눈에 보이는 정도를 JOD로 낸다. 10은 차이가 보이지 않음이고, 1 JOD의 차이는 75%의 사람이 더 나은 쪽을 고르는 차이다. 화면의 해상도, 크기, 보는 거리, 밝기를 정해야 한다. MIT 허가이고 CPU에서도 돌지만 느리다([repo](https://github.com/gfxdisp/ColorVideoVDP/), [논문](https://www.cl.cam.ac.uk/~rkm38/pdfs/mantiuk2024_ColorVideoVDP.pdf)).
  - S24+를 2340×1080, 6.7인치, 30 cm로 두면 각도 1도에 화소가 약 79개다(조사한 에이전트의 셈). 0.5배로 그리면 내부 해상도는 1도에 약 40화소다.
  - 어디가 얼마나 다른지를 지도로 그릴 수 있다. 사람이 느끼는 거슬림이나 눈길이 가는 곳은 본뜨지 않는다.
- **FovVideoVDP (`pip install pyfvvdp`):** README가 깜박임과 떨림(judder) 같은 시간의 결함을 예측한다고 적는다. `standard_phone` 화면이 들어 있다([repo](https://github.com/gfxdisp/FovVideoVDP)).
- **NVIDIA FLIP (`pip install flip-evaluator`):** 기준 그림과 시험 그림을 번갈아 볼 때의 차이를 화소마다 지도로 낸다. 각도 1도의 화소 수를 정한다. 영상용 판은 찾지 못했다([repo](https://github.com/NVlabs/flip)).
- **움직임을 보정한 시간 지표:** 앞 프레임을 움직임만큼 옮겨 놓고 차이를 재면, 정상적인 움직임을 깜박임으로 세지 않는다. ReVQ-2k는 렌더링 영상 2,000개에 사람의 평가 57,450개를 모은 자료이고, 깜박임과 움직이는 계단을 따로 매긴다([ReVQ](https://mob-fgsr.github.io/ReVQ)).
- **프레임 간격:** 그림 지표 밖의 갈래다. 안드로이드의 문서는 33/16/49 ms 같은 간격을 끊김으로 느낀다고 적고([Frame Pacing](https://developer.android.com/games/sdk/frame-pacing)), Perfetto의 FrameTimeline이 끊긴 프레임을 표시한다([Perfetto](https://perfetto.dev/docs/data-sources/frametimeline)). Godot의 점검 목록도 있다([jitter and stutter](https://docs.godotengine.org/en/4.8/tutorials/rendering/jitter_stutter.html)).

## 기준 그림을 만드는 법

- **많이 겹쳐 그리기:** 그래픽 논문들은 같은 프레임을 훨씬 높은 해상도로 그려 줄인 것을 참으로 쓴다(DLSS, QRISP 자료). 언리얼의 Movie Render Queue는 공간과 시간의 표본을 모아 그린다([Epic](https://dev.epicgames.com/documentation/en-us/unreal-engine/cinematic-rendering-image-quality-settings-in-unreal-engine)).
- **Godot:** 배율을 1보다 크게 하면 슈퍼샘플링이 되고, 정수배(2.0)가 가장 깔끔하다([Godot](https://docs.godotengine.org/en/4.8/tutorials/3d/resolution_scaling.html)).
- **FSR1의 한계:** 공간만 보는 확대라서 입력이 이미 계단이 없어야 한다([AMD](https://gpuopen.com/fidelityfx-superresolution/)). MSAA는 반사광의 계단을 고치지 못한다([Godot AA](https://docs.godotengine.org/en/4.8/tutorials/3d/3d_antialiasing.html)).

## 관찰자 한 명으로 판정을 모으는 법

- **둘 중 하나 고르기(2AFC):** 네 가지 주관 평가 방법 가운데 가장 정확하고 품이 적게 들었다([Mantiuk 2012](https://www.cl.cam.ac.uk/~rkm38/pdfs/mantiuk12cfms.pdf)).
- **척도로 바꾸기:** Thurstone과 Bradley–Terry는 거의 같은 결과를 낸다. `pwcmp`는 JOD 척도와 신뢰 구간을 낸다([pwcmp](https://github.com/mantiuk/pwcmp)). 파이썬에서는 `choix`가 있다([choix](https://github.com/lucasmaystre/choix)).
- **무엇을 보여 줄지 고르기:** ASAP은 지금까지의 고름을 보고 가장 많이 알려 줄 다음 쌍을 고른다([ASAP](https://github.com/gfxdisp/asap)).
- **문턱 찾기:** QUEST+는 차이가 보이기 시작하는 값을 적은 시행으로 찾는다([questplus](https://questplus.readthedocs.io/en/doc/qp.html)).
- **관찰자 한 명:** 한 사람을 반복의 단위로 삼는 설계도 정당하다. 블라인드로, 되풀이해서 묻는 것이 조건이다([Smith & Little 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC6267527)).
- **시행 수:** 1 JOD(75%)를 50%와 가르는 데 평균 20번쯤이 든다(조사한 에이전트의 셈).
- **지표 보정:** ITU-T P.1401은 실험마다 지표를 판정에 맞추는 사상과 오차의 셈을 정한다([ITU](https://www.itu.int/rec/T-REC-P.1401)).

## 움직임의 자연스러움

- **객관 지표:** 발의 미끄러짐(발끝이 5 cm 아래에 있는데 0.2 m/s보다 빠르면 미끄러짐)([Kimodo](https://research.nvidia.com/labs/sil/projects/kimodo/docs/benchmark/metrics.html)). 모션 캡처의 통계 모형으로 자연스러움을 매긴 연구가 있다([CMU](https://www.ri.cmu.edu/publications/a-data-driven-approach-to-quantifying-natural-human-motion)).
- **걸음새의 성별, 나이, 무게:**
  - 점으로만 그린 걸음에서도 성별이 보이지만, 멈춘 그림에서는 보이지 않는다([Kozlowski & Cutting 1977](https://doi.org/10.3758%2fBF03198740)).
  - 움직임 성분이 몸의 구조보다 성별을 더 많이 알려 준다([Troje 2002](https://core.ac.uk/download/357551519.pdf), [BioMotionLab](https://www.biomotionlab.ca/walking/)).
  - 엉덩이의 흔들림, 무릎 굽힘, 팔 흔들기, 튀어 오름이 크면 젊게 보인다([Gunns 2002](https://www.ffri.hr/~ibrdar/komunikacija/seminari/Gunns,%202002%20-%20Victim%20selection%20and%20kinematics.pdf)).
  - 든 무게를 움직임만으로 알아본다([Bingham 1987](https://palab.sitehost.iu.edu/Resources/Publications/1980-1989/Bingham1987a.pdf)).
- **불쾌한 골짜기:** 움직임이 좋아지면 받아들이기 쉬워졌고, 움직임이 골짜기를 깊게 하지는 않았다([Piwek 2014](https://researchportal.bath.ac.uk/en/publications/empirical-evaluation-of-the-uncanny-valley-hypothesis-fails-to-co/)). 로우폴리의 주인공에게는 움직임과 화풍이 어긋나는 것이 더 큰 위험이다.

## 지형과 재질의 자연스러움

- **크기에 따라 다른 거칠기:** 실제 지형의 프랙털 차원은 크기에 따라 바뀐다. 한 크기의 노이즈는 모든 크기에서 고르게 울퉁불퉁하다([Mark & Aronson 1984](https://www.scilit.net/publications/20d83bb46d5617151a41122e8ab0dd03)).
- **빙하 골짜기의 단면:** y = a·x^b로 맞추면 빙하 골짜기의 b는 2에 가깝다([Svensson 1959](https://resolve.cambridge.org/core/journals/journal-of-glaciology/article/is-the-crosssection-of-a-glacial-valley-a-parabola/EE16DB83DA62DE75D671DE955242CD43)). 빙하가 깎은 피오르드랜드는 평균 1.54, 강이 깎은 말버러는 1.28이었다([Nat. Comms](https://link.springer.com/article/10.1038/ncomms9028)).
- **지형의 그럴듯함:** 지형 모양의 종류(geomorphon)가 섞인 비율로 사람이 느끼는 사실감을 예측했다([PTRM](https://cs.purdue.edu/cgvlab/www/publications/Rajasekaran22TaP)).
- **사실감과 그럴듯함:** 사진 같은 사실감과 기능의 사실감은 다르다([Ferwerda 2003](https://w1.graphics.cornell.edu/pubs/2003/Fer03.pdf)). 게임에서는 세계의 안쪽 논리가 맞는 것이 중요하다는 주장이 있다([GDC](https://www.gamedeveloper.com/game-platforms/gdc-lyon-antonov-talks-visual-design-i-half-life-2-i-)).
- **그럴듯함과 일관성:** 가상 환경의 그럴듯함은 단서들이 서로 맞는지에서 온다([Slater & Skarbez](https://discovery-pp.ucl.ac.uk/id/eprint/1550432/1/Slater_SkarbezTVCG.pdf)).

## AI 평가자의 한계

- **두 장을 견줄 때 가장 낫다:** 여러 장을 점수로 매기거나 순위를 낼 때보다, 두 장을 견줄 때 사람과 가장 잘 맞았다([MLLM-as-a-Judge](https://proceedings.mlr.press/v235/chen24h.html)).
- **순서의 영향:** 보여 주는 순서에 따라 판정이 바뀐다([2406.09397](https://arxiv.org/pdf/2406.09397)).
- **낮은 수준의 시각과 시간:** 화질 같은 낮은 수준의 시각은 불안정하고([Q-Bench](https://iclr.cc/virtual/2024/poster/19616)), 영상의 시간 품질은 사람보다 크게 낮다([Q-Bench-Video](https://arxiv.org/html/2409.20063v2)).
- **여러 평가자:** 다른 계열의 평가자를 모으면 한 평가자의 치우침이 줄어든다([PoLL](https://arxiv.org/abs/2404.18796v2)).

## 관련된 쪽

- [자연스러움을 찾는 방법](naturalness-method.md)
- [독립 평가자](../game/blind-critics.md)
- [실제 피요르드의 벽을 재는 방법](../world/fjord-wall-measurement.md)
- [전사의 걸음새](../hero/warrior-gait.md)
