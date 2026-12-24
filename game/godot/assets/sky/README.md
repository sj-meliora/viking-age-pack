# 하늘의 그림

밤하늘의 별, 은하수, 달의 그림과 그 출처다. 셋 다 [`../../tools/make_night_sky.py`](../../tools/make_night_sky.py)가 공개 자료를 받아서 게임에 맞게 고쳐 구웠다. (Claude가 정한 결정, #41)

| 파일 | 무엇인가 | 원본 | 사용 조건 |
|---|---|---|---|
| `stars.png` | 6등급까지의 별 5,044개의 자리, 밝기, 색. 서기 845년의 하늘에 맞춰 자리를 옮겼다. | [d3-celestial](https://www.npmjs.com/package/d3-celestial) 0.7.35의 별 목록 (히파르코스 목록 XHIP) | BSD 3-Clause. 아래에 전문을 옮겼다. |
| `milkyway.png` | 은위 -32~32도의 은하수 띠. 게임의 노출에 맞게 밝기를 눌렀다. | Kevinmloch가 bsrender로 그린 [은하수](https://commons.wikimedia.org/wiki/File:Milky_Way_360_equirectangular_rendering_with_foreground_stars_removed.png) (Gaia EDR3, ESA/Gaia/DPAC). npm의 `astraeus-data` 0.15.1에서 받았다. | **CC BY-SA 4.0**. 고쳐 만든 이 파일도 같은 조건을 따른다. 게임을 나누어 줄 때 만든 사람과 조건을 적는다. |
| `moon.png` | 지구에서 본 달의 앞면 | NASA SVS의 CGI Moon Kit (SVS 4720, LRO의 LROC). npm의 `astraeus` 0.15.1에서 받았다. | NASA의 공개 자료. 출처를 적는다. |

- `astraeus-data`의 안내문에는 은하수의 조건이 한 곳에는 CC BY-SA 4.0, 다른 곳에는 CC BY 4.0으로 적혀 있다. 더 엄한 CC BY-SA 4.0을 따른다.
- `clouds.png`는 이 문서의 출처와 무관한, 전부터 있던 구름의 그림이다.
- 받은 원본은 저장소에 넣지 않았다. 다시 만들려면 `python3 game/godot/tools/make_night_sky.py <받은 파일을 둘 폴더>`를 실행한다.

## d3-celestial의 사용 조건

```
Copyright (c) 2015, Olaf Frohn
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
