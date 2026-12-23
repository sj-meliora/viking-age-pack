#!/usr/bin/env python3
"""발소리가 발이 닿은 때와 얼마나 어긋나는지 잰다 (#42).

  tools/godot.sh --headless -- --test=soles --out=<파일.json>
  tools/godot.sh --headless -- --test=sound --spots=step-grass,step-path,step-gravel,step-wood,step-water,run-grass,run-gravel --out=<폴더>
  python3 tools/check_steps.py <파일.json> [<폴더>]

- 파일: hero.gd가 알린 때에 앞선 시간(lead)을 더한 값과, 발바닥의 점이 땅에 닿은 때(높이 8 mm)의 차이. 30, 60, 120 fps에서 잰다.
- 폴더: 내라고 한 때와, 받아 적은 소리가 시작한 때의 차이. 소리의 시계(그때까지 섞은 소리의 양)로 잰다. 화면 없이 돌 때에는
  소리의 시계가 게임의 시계와 다르게 가기 때문이다. 기기가 소리를 내보내는 시간은 여기서 잴 수 없다.
기준 (Claude가 정한 결정): 둘 다 |중앙값| + 흩어짐(90%)이 50 ms 안
"""
import json, os, sys
import numpy as np
import scipy.signal as ss

bad = 0
def show(name, o):
    global bad
    o = np.array(o); m = np.median(o); s = np.percentile(np.abs(o - m), 90); ok = abs(m) + s < 0.05; bad += not ok
    print(f"{name:28s} {len(o):3d} {m * 1000:5.0f} ms {s * 1000:5.0f} ms  {'' if ok else '기준 밖'}")

print(f"{'':28s} {'발':>3s} {'늦음':>7s} {'흩어짐':>7s}")
for q in json.load(open(sys.argv[1])):
    r = np.array(q["rows"]); real = {"heel": [], "toe": []}
    for i, k in ((1, "heel"), (2, "toe"), (3, "heel"), (4, "toe")):
        h = r[:, i]
        for m in range(1, len(h)):
            if h[m] < 0.008 <= h[m - 1]: real[k].append(r[m - 1, 0] + (h[m - 1] - 0.008) / (h[m - 1] - h[m]) / q["fps"])
    o = []
    for t, part, first in q["events"]:
        d = np.array(real[part]) - (t + q["lead"])
        if len(d) and first and np.abs(d).min() < 0.2: o.append(-d[np.abs(d).argmin()])
    show(f"{q['name']} {q['fps']:.0f} fps, {q['lead'] * 1000:.0f} ms 앞섬", o)
if len(sys.argv) > 2:
    d = sys.argv[2]
    for q in json.load(open(os.path.join(d, "sound.json"))):
        if not q["name"].startswith(("step-", "run-")): continue
        sr = q["rate"]; m = np.fromfile(os.path.join(d, q["name"] + ".f32"), "<f4").reshape(-1, 2).mean(1).astype(float)
        h = ss.sosfilt(ss.butter(2, 150, "hp", fs=sr, output="sos"), m); n = int(0.004 * sr); e = np.sqrt(np.convolve(h ** 2, np.ones(n) / n, "same")); o = []
        for s in q["steps"]:
            a, b = int((s[5] - 0.02) * sr), int((s[5] + 0.12) * sr)
            if not s[4] or s[5] < 0.2 or b > len(e): continue
            w = e[a:b]; o.append(int(np.argmax(w > 0.15 * w.max())) / sr - 0.02)
        show(q["name"] + " (소리)", o)
sys.exit(1 if bad else 0)
