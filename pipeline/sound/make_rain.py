#!/usr/bin/env python3
"""원해의 궂은 날에 들리는 빗소리를 만든다 (Claude가 정한 결정).

굵은 방울이 떨어지는 비(rain_drops)와 세차게 쏟아지는 비(rain_pour)를 따로 둔다. 게임(boat_sounds.gd)이 비의 세기에 따라 섞는다.
비는 원래 고른 소리라서 녹음의 바탕 잡음과 가리기 어렵다. 그래서 방울이 하나하나 들리는 녹음을 고르고, 거슬리기 쉬운 7 kHz 위와 웅웅거리는 160 Hz 밑을 덜어 낸다.

  python3 pipeline/sound/make_rain.py [나갈 폴더]     # 기본: game/godot/assets/sound

녹음: "rain_session_10sec_2007.wav"(freesound.org의 50056번)와 "rain_session_13sec_2007.wav"(50058번), vibe_crc, CC0 1.0.
한 사람이 같은 장비로 녹음한 것이라 섞어도 결이 이어진다. 소리 자료 묶음 FSD50K에 든 파일을 받는다.
"""
import hashlib, os, sys, tempfile, urllib.request
import numpy as np
import make_sounds as M

SR = M.SR
URL = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips/dev/%d.wav"
SHA = {50056: "90061a660805a685b7660ccfec859edb4dedf9e44bcddb97928d3340ba205f8e", 50058: "dba614aaf32b842d7636ec84910f3e910c2ccdd385c440eafca69b6a4aeb9c8f"}
LOUD = -27 # LUFS


def fetch(n):
    path = os.path.join(tempfile.gettempdir(), "rain_%d.wav" % n)
    if not os.path.exists(path): urllib.request.urlretrieve(URL % n, path)
    data = open(path, "rb").read()
    assert hashlib.sha256(data).hexdigest() == SHA[n], "녹음의 지문이 다르다"
    return M.decode(data).mean(1)[:, None]


def wide(x):
    """한 귀의 녹음을 두 귀로 넓힌다: 오른쪽은 같은 비의 다른 때를 듣는다. 되풀이되는 소리라 끝을 넘으면 처음으로 이어진다"""
    return np.hstack([x, np.roll(x, len(x) // 2 + SR // 3, axis=0)])


def build(x, split, p):
    x = x[int(0.15 * SR):-int(0.15 * SR)]
    x = M.lp(M.hp(x, 160, 3), 7000, 2)
    x = M.expand(x, split, p)      # 방울 사이의 바닥을 낮춘다
    x = M.level(x, 2.5, 0.8)       # 되풀이될 때 같은 자리가 또 커지지 않게 한다
    x = wide(M.loop(x, 1.5))
    x = x * 10 ** ((LOUD - M.kweight(x)) / 20)
    return M.limit(x, 0.8)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else M.OUT
    os.makedirs(out, exist_ok=True)
    for n, y in (("rain_drops", build(fetch(50056), 900, 0.7)), ("rain_pour", build(fetch(50058), 900, 0.35))):
        f = os.path.join(out, n + ".ogg")
        M.save(f, y)
        a, b = M.quiet(y)
        print(f"{n:11s} {len(y) / SR:5.1f}초, {M.kweight(y):.1f} LUFS, 바닥 {a:.1f} / 봉우리 {b:.1f} dB, {os.path.getsize(f) // 1024} KB")


if __name__ == "__main__":
    main()
