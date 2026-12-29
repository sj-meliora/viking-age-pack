#!/usr/bin/env python3
"""게임에서 받아 적은 말소리(--test=voice)를 잰다 (#86).

  /opt/godot-dl/Godot_v4.8-stable_linux.x86_64 --headless --path game/godot -- --test=voice --out=<폴더>
  python3 game/godot/tools/check_voice.py <폴더>

- 어긋남: 자막이 뜬 때와 말소리가 시작된 때의 차이. 0.1초를 넘지 않아야 한다. 말의 끝이 자막보다 늦어도 안 된다
- 또렷함: 폰 스피커가 내는 500 Hz 위에서, 말의 크기에서 그때의 다른 소리(바깥 + 화덕)의 크기를 뺀 값. 12 dB을 넘어야 한다
- 낮춤: 말하기 전과 말하는 동안의 다른 소리의 차이(dB)
- 끊음: 돌아가기를 누른 뒤 말소리가 사라지기까지. 0.2초 안이고, 끊긴 자리에서 튀지 않아야 한다
기준은 Claude가 정했다. 말이 알아듣기 쉬운지는 사용자가 듣고 판정한다."""
import json, os, sys
import numpy as np
import scipy.signal as ss

d, bad = sys.argv[1], []
db = lambda p: 10 * np.log10(max(float(p), 1e-12))
for s in json.load(open(os.path.join(d, "voice.json"))):
    r = s["rate"]
    b = {k: np.fromfile(os.path.join(d, f"{s['name']}-{k}.f32"), "<f4").reshape(-1, 2).mean(axis=1) for k in ("Voice", "Outside", "Hearth")}
    n = min(map(len, b.values()))
    v, o = b["Voice"][:n], (b["Outside"][:n] + b["Hearth"][:n])
    hp = ss.butter(4, 500, "hp", fs=r, output="sos")
    vh, oh = ss.sosfilt(hp, v), ss.sosfilt(hp, o)
    on = [q for q in s["notes"] if q[1] == "on"]
    off = {}
    for q in s["notes"]:
        if q[1] == "off": off.setdefault(q[2], []).append(q[0])
    lag, clear, late = [], [], []
    first = on[0][0]
    for q in on:
        end = next((e for e in off.get(q[2], []) if e > q[0]), n)
        if q[3] <= 0 or end >= s["cut"] > 0: continue
        e = np.abs(v[q[0]:end])
        hit = np.flatnonzero(e > e.max() * 0.02)
        lag.append(hit[0] / r - 0.04)  # 소리의 앞에는 0.04초의 빈 때가 있다
        late.append(max(0, q[3] - (end - q[0]) / r))
        clear.append(db(np.mean(vh[q[0]:end] ** 2)) - db(np.mean(oh[q[0]:end] ** 2)))
    quiet = db(np.mean(oh[int(.2 * r):first - int(.1 * r)] ** 2)); under = db(np.mean(oh[first + int(.3 * r):first + int(3 * r)] ** 2))
    tail = np.flatnonzero(np.abs(v[s["cut"]:]) > 10 ** (-60 / 20))
    stop = (tail[-1] + 1) / r if len(tail) else 0.0
    w = v[s["cut"]:s["cut"] + int(.3 * r)]
    jump = float(np.abs(np.diff(w)).max()) if len(w) > 1 else 0.0
    was = float(np.abs(np.diff(v[:s["cut"]])).max())
    print(f"{s['name']}: 줄 {len(lag)}, 어긋남 {min(lag):+.3f}~{max(lag):+.3f}초, 또렷함 {min(clear):.0f}~{max(clear):.0f} dB, "
          f"다른 소리 {quiet:.0f} -> {under:.0f} dB, 끊음 {stop:.2f}초, 끊긴 자리의 튐 {jump / was:.2f}배")
    if max(map(abs, lag)) > 0.1: bad.append(s["name"] + ": 자막과 어긋남")
    if max(late) > 0: bad.append(s["name"] + ": 말이 끝나기 전에 넘어감")
    if min(clear) < 12: bad.append(s["name"] + ": 다른 소리에 묻힘")
    if stop > 0.2 or jump > was: bad.append(s["name"] + ": 끊김")
print("목소리 시험:", "통과" if not bad else "실패 " + ", ".join(bad))
sys.exit(bool(bad))
