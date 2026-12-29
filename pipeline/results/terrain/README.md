# 게임에 넣는 땅

집의 땅(`terrain.*`, `far.png`, `splat.png`, `water.png`)은 [`../../terrain/bake.py`](../../terrain/bake.py)가 함수로 지어낸 것을 굽는다. 다른 사람의 자료는 들어 있지 않다.

집의 맵의 지도 그림(`home-map.png`, `home-map-winter.png`, `home-map.json`)은 [`../../terrain/minimap.py`](../../terrain/minimap.py)가 위의 땅과 농장의 자료(`../farm`, `../longhouse`)로 그린다. 게임의 미니맵이 쓴다.

원해의 땅(`offshore.*`, `offshore-map.png`, `offshore-chart.png`)은 [`../../terrain/bake_offshore.py`](../../terrain/bake_offshore.py)가 **실제 높이 자료**를 고쳐서 굽는다.

| 자료 | 쓴 곳 | 출처와 조건 |
|---|---|---|
| 노르웨이 로포텐 제도, 헤닝스베르 앞바다의 높이 (북위 68.137, 동경 14.225 둘레 20 km) | 바위섬과 산의 메시, 기울기의 그림, 어장의 작은 지도 | © Kartverket, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). AWS의 공개 [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)로 받았다. 자료를 모은 곳의 [출처 목록](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) |

- **고친 것:** 지금의 항구 방파제를 지우고, 물 밑의 깊이를 짓고, 높이 자료보다 잔 바위의 굴곡을 더했다. 거리와 높이는 실제와 같다.
- **밝히는 곳:** 이 문서와 `offshore.json`의 `source`. 게임 안의 출처 화면은 아직 없다. 만들 때 함께 넣는다.
