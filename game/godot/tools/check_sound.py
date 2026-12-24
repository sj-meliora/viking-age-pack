#!/usr/bin/env python3
"""게임에서 받아 적은 소리(--test=sound)의 크기와 이어짐, 좌우를 잰다 (#38).

  tools/godot.sh --headless -- --test=sound --out=<폴더>
  python3 tools/check_sound.py <폴더> [그림.png]

- LUFS: 전체의 크기. 순간: 0.4초마다의 크기의 가장 작은 값과 큰 값. 봉우리: dBFS
- 튐: 이웃한 0.1초의 크기가 갑자기 커진 폭의 최댓값(dB). 물결이나 불티처럼 본래 튀는 소리는 크다
- 좌우: 왼쪽에서 오른쪽을 뺀 크기(dB)의 범위
- 폰 바닥: 폰 스피커가 내는 500 Hz 위에서, 0.1초마다 잰 크기의 아래 10%(dB). 늘 깔려 있는 잡음의 크기다. 틈: 위 5%와의 차이
- start: 켠 직후 화면이 멈춘 동안의 소리. 소리를 켠 때보다 앞에서는 완전히 조용해야 한다
- torch-near: 횃불 곁에서 카메라를 한 바퀴 돌리는 동안 크기가 3 dB 넘게 바뀌지 않아야 한다. torch-apart: 7 m 떨어진 곳에서는 카메라가 횃불 곁을 지나도 횃불이 들리지 않아야 한다
기준 (Claude가 정한 결정): 봉우리 -3 dBFS 아래, -18 LUFS 아래, 마당과 밭(잔잔할 때)의 폰 바닥 -58 dB 아래, 물가의 틈 9 dB 넘게.
처음에는 "소리가 끊긴 곳이 없다"를 기준으로 삼았다가, 모든 자리에 잡음을 깔아 "지지직거리는 노이즈"라는 판정을 받았다. 조용한 곳은 조용해야 한다
"""
import glob, json, os, sys
import numpy as np
import scipy.signal as ss
from scipy.io import wavfile


def kweight(x, sr):
    # BS.1770의 두 필터를 그 표본율에 맞춰 다시 구한다
    def shelf(f0, g, q):
        a = 10 ** (g / 40); w = 2 * np.pi * f0 / sr; al = np.sin(w) / (2 * q); c = np.cos(w); r = 2 * np.sqrt(a) * al
        b = [a * ((a + 1) + (a - 1) * c + r), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - r)]
        d = [(a + 1) - (a - 1) * c + r, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - r]
        return np.array(b) / d[0], np.array(d) / d[0]
    def hp(f0, q):
        w = 2 * np.pi * f0 / sr; al = np.sin(w) / (2 * q); c = np.cos(w)
        return np.array([(1 + c) / 2, -(1 + c), (1 + c) / 2]) / (1 + al), np.array([1 + al, -2 * c, 1 - al]) / (1 + al)
    b, a = shelf(1681.97, 4.0, 0.7072); x = ss.lfilter(b, a, x, axis=0)
    b, a = hp(38.135, 0.5003); return ss.lfilter(b, a, x, axis=0)


def loud(p): return -0.691 + 10 * np.log10(np.maximum(p, 1e-12))


def blocks(k, sr, w, h):
    n, s = int(w * sr), int(h * sr)
    return np.array([(k[i:i + n] ** 2).mean(0) for i in range(0, max(1, len(k) - n + 1), s)])


def main():
    d = sys.argv[1]; bad = 0; rows = []
    info = {q["name"]: q for q in json.load(open(os.path.join(d, "sound.json")))} if os.path.exists(os.path.join(d, "sound.json")) else {}
    print(f"{'자리':12s} {'LUFS':>6s} {'순간':>14s} {'봉우리':>7s} {'튐':>5s} {'좌우':>13s} {'폰 바닥':>6s} {'틈':>5s}")
    for f in sorted(glob.glob(os.path.join(d, "*.wav"))):
        sr, x = wavfile.read(f); x = x.astype(float) / 32768; x = x if x.ndim == 2 else np.stack([x, x], 1)
        if f.endswith("/start.wav"):
            q = info["start"]; a = np.abs(x[:max(1, int((q["woke"] - 0.15) * sr))]).max(); e = 20 * np.log10(np.sqrt((x[int((q["woke"] + 2.5) * sr):] ** 2).mean()) + 1e-9)
            ok = a < 1e-4 and q["woke"] > q["stall"] and e > -70; bad += not ok
            print(f"start        멈춤 {q['stall']:.1f}초, 소리는 {q['woke']:.1f}초부터. 그전의 최댓값 {a:.5f}, 켠 뒤 {e:.0f} dB  {'' if ok else '기준 밖'}"); continue
        x = x[int(0.3 * sr):]
        k = kweight(x, sr); m = blocks(k, sr, 0.4, 0.1); t = blocks(k, sr, 0.1, 0.1)
        tot = loud((k ** 2).mean(0).sum()); mo = loud(m.sum(1)); st = np.diff(loud(t.sum(1))); lr = 10 * np.log10((m[:, 0] + 1e-12) / (m[:, 1] + 1e-12)); pk = 20 * np.log10(np.abs(x).max() + 1e-9)
        n = os.path.basename(f)[:-4]
        h = ss.sosfilt(ss.butter(4, 500, "hp", fs=sr, output="sos"), x.mean(1)); e = 10 * np.log10(blocks(h[:, None], sr, 0.1, 0.1)[:, 0] + 1e-12); lo, up = np.percentile(e, 10), np.percentile(e, 95)
        ok = tot < -18 and pk < -3 and (n not in ("yard", "field") or lo < -58) and (n not in ("shore", "jetty", "shore-turn") or up - lo > 9); bad += not ok
        print(f"{os.path.basename(f)[:-4]:12s} {tot:6.1f} {mo.min():6.1f}~{mo.max():6.1f} {pk:7.1f} {st.max():5.1f} {lr.min():5.1f}~{lr.max():5.1f} {lo:6.1f} {up - lo:5.1f}  {'' if ok else '기준 밖'}")
        if n in ("torch-near", "torch-apart") and n in info:
            v = np.array([t[4] for t in info[n]["track"][5:]]); ok = np.ptp(v) < 3 and v.min() > -12 if n == "torch-near" else v.max() < -60; bad += not ok
            print(f"{'':12s} 횃불의 크기 {v.min():.1f}~{v.max():.1f} dB  {'' if ok else '기준 밖'}")
        rows.append((os.path.basename(f)[:-4], sr, x, mo))
    if len(sys.argv) > 2:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(len(rows), 1, figsize=(11, 1.5 * len(rows)), squeeze=False)
        for a, (n, sr, x, mo) in zip(ax[:, 0], rows):
            q, t, z = ss.spectrogram(x.mean(1), sr, nperseg=2048, noverlap=1024); a.pcolormesh(t, q / 1000, 10 * np.log10(z + 1e-12), vmin=-110, vmax=-50, shading="auto", rasterized=True)
            a.set_yscale("symlog", linthresh=1); a.set_ylim(0.05, 16); a.set_ylabel(n, rotation=0, ha="right")
        fig.tight_layout(); fig.savefig(sys.argv[2], dpi=90)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
