"""옷 그림과 맨몸 그림의 윤곽 차이로 옷의 두께를 잰다 (모델 좌표, m).
실행: python3 pipeline/humanoid/garment_profile.py <out.json>  (repo의 맨 위 폴더에서)"""
import sys, json
sys.path.insert(0, "pipeline/humanoid")
import numpy as np
from analyze import View
P = "inputs/people/"
H = 1.90
out = {}
# 앞모습 (A 자세): 몸통의 왼쪽, 오른쪽 두께
b = View(P + "hero-body-a.png", H); c = View(P + "hero-clothed-a.png", H)
def widest(v, z):
    s = v.segs(v.row(z)); return max(s, key=lambda t: t[1] - t[0]) if s else None
cx = float(np.mean([np.mean(widest(b, z)) for z in (0.95, 1.0, 1.05)])); out["front_cx_px"] = cx
CROTCH = 0.83
def central(v, z, cx):
    segs = v.segs(v.row(z))
    if z < CROTCH:  # 두 다리(또는 치맛자락)를 하나로 본다
        segs = [t for t in segs if abs((t[0] + t[1]) / 2 - cx) < 0.30 * v.S]
        return (segs[0][0], segs[-1][1]) if segs else None
    for a, e in segs:
        if a <= cx <= e: return a, e
    return None
lat = []
for z in np.arange(0.60, 1.62, 0.01):
    sb, sc = central(b, z, cx), central(c, z, cx)
    if sb and sc:
        lat.append([round(z, 3), round((sb[0] - sc[0]) / b.S, 4), round((sc[1] - sb[1]) / b.S, 4),
                    round((sb[0] - cx) / b.S, 4), round((sb[1] - cx) / b.S, 4), round((sc[0] - cx) / c.S, 4), round((sc[1] - cx) / c.S, 4)])
out["front_lat"] = lat  # z, 오른쪽(화면 왼쪽) 두께, 왼쪽 두께, 몸의 x 범위, 옷의 x 범위
# 옆모습 (T 자세): 앞, 뒤 두께
b2 = View(P + "hero-body-t-left.png", H); c2 = View(P + "hero-clothed-t-left.png", H)
cy = float(np.mean([np.mean(widest(b2, z)) for z in (0.95, 1.0, 1.05)])); out["side_cy_px"] = cy
dep = []
for z in np.arange(0.60, 1.62, 0.01):
    sb, sc = central(b2, z, cy), central(c2, z, cy)
    if sb and sc:
        dep.append([round(z, 3), round((sb[0] - sc[0]) / b2.S, 4), round((sc[1] - sb[1]) / b2.S, 4),
                    round((sb[0] - cy) / b2.S, 4), round((sb[1] - cy) / b2.S, 4), round((sc[0] - cy) / c2.S, 4), round((sc[1] - cy) / c2.S, 4)])
out["side_dep"] = dep  # z, 앞 두께, 뒤 두께, ...
# 아랫단: 앞모습(x에 따라)과 옆모습(y에 따라)
rgb = c.rgb.astype(float); blue = c.mask & (rgb[..., 2] > rgb[..., 0] + 25)
cols = np.where(blue[int(c.row(0.9)):int(c.row(0.6))].any(0))[0]
out["hem_front"] = [[round((x - cx) / c.S, 4), round(c.z(np.where(blue[:, x])[0][-1]), 4)] for x in range(cols[0] + 2, cols[-1] - 1, 8)]
rgb2 = c2.rgb.astype(float); blue2 = c2.mask & (rgb2[..., 2] > rgb2[..., 0] + 25)
cols = np.where(blue2[int(c2.row(0.9)):int(c2.row(0.6))].any(0))[0]
out["hem_side"] = [[round((x - cy) / c2.S, 4), round(c2.z(np.where(blue2[:, x])[0][-1]), 4)] for x in range(cols[0] + 2, cols[-1] - 1, 8)]
# 소매: A 자세 앞모습에서 팔의 축에 수직인 선을 따라 몸과 옷의 폭
def arm_profile(side):
    # 모델의 뼈 자리(A 쉬는 자세): 어깨관절, 팔꿈치, 손목 (rig에서 읽은 값)
    J = {"L": [(0.224, 1.445), (0.384, 1.239), (0.544, 1.075)], "R": [(-0.224, 1.445), (-0.384, 1.239), (-0.544, 1.075)]}[side]
    res = []
    for seg in range(2):
        (x0, z0), (x1, z1) = J[seg], J[seg + 1]
        d = np.array([x1 - x0, z1 - z0]); L = np.linalg.norm(d); d /= L; n = np.array([-d[1], d[0]])
        for t in np.arange(0.0, 1.0001, 0.05):
            p = np.array([x0, z0]) + d * L * t
            def ext(v, ccx):
                vals = []
                for s in np.arange(-0.15, 0.15, 0.001):
                    q = p + n * s; col = int(round(ccx + q[0] * v.S)); row = int(round(v.row(q[1])))
                    if 0 <= row < v.mask.shape[0] and 0 <= col < v.mask.shape[1] and v.mask[row, col]: vals.append(s)
                    elif vals and s > 0: break
                    elif s < 0: vals = []
                # 축을 포함하는 연속 구간
                return (min(vals), max(vals)) if vals else None
            eb, ec = ext(b, cx), ext(c, cx)
            if eb and ec:
                res.append([seg, round(t, 2), round(eb[0], 4), round(eb[1], 4), round(ec[0], 4), round(ec[1], 4)])
    return res
out["sleeve_L"] = arm_profile("L"); out["sleeve_R"] = arm_profile("R")
json.dump(out, open(sys.argv[1], "w"), indent=0)
print("front_lat", len(lat), "side_dep", len(dep))
for r in lat[::8]: print("F", r)
for r in dep[::8]: print("S", r)
for r in out["sleeve_L"]: print("L", r)
