#!/usr/bin/env python3
"""원해의 새 떼가 우는 소리를 만든다 (#80).

아이슬란드 서쪽 아르나르스타피의 절벽에서 녹음한 새 소리에서 울음을 마디마다 잘라 짧은 파일로 둔다. 언제 어디서 들릴지는 게임(flock.gd)이 정한다.
그 바닷가에서 가장 흔한 갈매기는 세가락갈매기라고 한다. 녹음의 설명에는 갈매기라고만 적혀 있어서, 종류까지 확인하지는 못했다.

  python3 pipeline/sound/make_gulls.py [나갈 폴더]     # 기본: game/godot/assets/sound

녹음: "seagul at Arnastapi.wav", eleonora_diana, freesound.org의 345024번, CC0 1.0. 소리 자료 묶음 FSD50K에 든 파일을 받는다. (Claude가 정한 결정)
"""
import glob, hashlib, os, sys, tempfile, urllib.request
import numpy as np
import make_sounds as M
import make_life as L

SR = M.SR
URL = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips/dev/345024.wav"
SHA = "fe7e75b6c2da10dab5d4cbb4bfd3617ae94450a495a952fa413b588895a84439"
# 울음의 자리(초). 여러 마리가 겹쳐 우는 마디다. 분류기가 새의 울음으로 가장 뚜렷이 듣는 자리를 골랐다. 0.7초씩 짧게 자르면 새로 듣지 못했다
CALLS = [(0.20, 1.50), (1.10, 3.10), (2.90, 4.50), (4.10, 5.40), (4.90, 6.50), (6.80, 8.10)]
QUIET = (9.6, 14.0) # 새가 울지 않는 자리: 바람만 있다


def fetch():
    path = os.path.join(tempfile.gettempdir(), "gull_345024.wav")
    if not os.path.exists(path): urllib.request.urlretrieve(URL, path)
    data = open(path, "rb").read()
    assert hashlib.sha256(data).hexdigest() == SHA, "녹음의 지문이 다르다"
    return M.decode(data).mean(1)


def build(x):
    x = L.bp(x, 1150, 9000) # 바람은 1 kHz 아래에 있고 울음은 1.7 kHz 위에 있다
    x = L.denoise(x, x[int(QUIET[0] * SR):int(QUIET[1] * SR)], 1.3, 0.10) # 더 세게 지우면(1.8, 0.02) 분류기가 전화벨이나 음악으로도 듣는다
    return {"gull_%d" % i: L.level(L.cut(x, a, b, 0.08, 0.25), -20) for i, (a, b) in enumerate(CALLS)}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else M.OUT
    os.makedirs(out, exist_ok=True)
    made = build(fetch())
    for f in glob.glob(os.path.join(out, "gull_*.ogg")): os.remove(f)
    size = 0
    for n, y in made.items():
        p = os.path.join(out, n + ".ogg")
        M.save(p, y)
        size += os.path.getsize(p)
        print(f"{n:8s} {len(y) / SR:5.2f}초")
    print("파일", len(made), "개, 모두", size // 1024, "KB")


if __name__ == "__main__":
    main()
