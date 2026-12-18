"""옷 입은 그림과 맨몸 그림의 다리 윤곽을 견줘서 바지와 각반이 살에서 뜬 두께를 잰다 (모델 좌표, m).
실행: python3 pipeline/humanoid/legwear_profile.py <out.json>  (repo의 맨 위 폴더에서)

- 앞모습(A 자세): 높이마다 두 다리의 바깥쪽과 안쪽 두께
- 옆모습(A 자세, 왼쪽 옆): 높이마다 다리의 앞쪽과 뒤쪽 두께. 뒤쪽과 무릎 위의 앞쪽은 두 다리를 합친 윤곽에서,
  정강이의 앞쪽은 가까운 다리의 앞선에서 잰다
- 색으로 바지(갈색), 각반(회색), 신발(가죽)의 경계 높이를 찾는다
"""
import sys, json
sys.path.insert(0, "pipeline/humanoid")
import numpy as np
from analyze import View

P = "inputs/people/"
H = 1.90
out = {}


def legs(v, z, cx):
    """높이 z에서 cx의 왼쪽(화면)과 오른쪽 다리의 구간"""
    segs = [t for t in v.segs(v.row(z)) if abs((t[0] + t[1]) / 2 - cx) < 0.25 * v.S]
    if not segs: return None, None
    if len(segs) == 1:  # 두 다리가 붙어 보이면 가운데에서 가른다
        a, e = segs[0]
        return (a, cx), (cx, e)
    return segs[0], segs[-1]


# 앞모습: 두 다리의 가운데(가랑이 아래 0.3~0.6 m에서 두 다리 사이의 틈의 가운데)
b = View(P + "hero-body-a.png", H)
c = View(P + "hero-clothed-a.png", H)


def gap_mid(v):
    xs = []
    for z in np.arange(0.30, 0.60, 0.02):
        s = [t for t in v.segs(v.row(z)) if abs((t[0] + t[1]) / 2 - v.mask.shape[1] / 2) < 0.3 * v.S]
        if len(s) >= 2: xs.append((s[0][1] + s[-1][0]) / 2)
    return float(np.median(xs))


cxb, cxc = gap_mid(b), gap_mid(c)
out["front_cx_px"] = [cxb, cxc]
front = []
for z in np.arange(0.06, 0.80, 0.01):
    lb, rb = legs(b, z, cxb)
    lc, rc = legs(c, z, cxc)
    if not (lb and lc): continue
    # 화면 왼쪽 = 인물의 오른쪽(R). 바깥쪽 = 가운데에서 먼 쪽
    rec = {"z": round(z, 3)}
    for side, sb, sc, sgn in (("R", lb, lc, -1), ("L", rb, rc, 1)):
        ob = (sb[0] - cxb) if sgn < 0 else (sb[1] - cxb)
        ib = (sb[1] - cxb) if sgn < 0 else (sb[0] - cxb)
        oc = (sc[0] - cxc) if sgn < 0 else (sc[1] - cxc)
        ic = (sc[1] - cxc) if sgn < 0 else (sc[0] - cxc)
        rec[side] = {"out": round(sgn * (oc / c.S - ob / b.S), 4), "in": round(sgn * (ib / b.S - ic / c.S), 4),
                     "body": [round(ib / b.S, 4), round(ob / b.S, 4)], "cloth": [round(ic / c.S, 4), round(oc / c.S, 4)]}
    front.append(rec)
out["front"] = front

# 옆모습 (A 자세, 인물의 왼쪽이 카메라를 향하고 얼굴은 화면의 왼쪽): 화면 왼쪽 = 앞
b2 = View(P + "hero-body-a-left.png", H)
c2 = View(P + "hero-clothed-a-left.png", H)
side = []
for z in np.arange(0.06, 0.80, 0.01):
    def span(v):
        s = v.segs(v.row(z))
        s = [t for t in s if t[1] - t[0] > 0.04 * v.S]
        return (s[0][0], s[-1][1]) if s else None
    sb, sc = span(b2), span(c2)
    if sb and sc:
        side.append({"z": round(z, 3), "front": round((sb[0] / b2.S - sc[0] / c2.S), 4),
                     "back": round((sc[1] / c2.S - sb[1] / b2.S), 4),
                     "body_w": round((sb[1] - sb[0]) / b2.S, 4), "cloth_w": round((sc[1] - sc[0]) / c2.S, 4)})
# 옆모습의 두 다리는 앞뒤로 엇갈려 있어서, 윤곽의 앞선은 건너편 다리(와 그 신발)의 앞선이다. 정강이에서는
# 가까운 다리의 앞선(윤곽 안의 밝기의 경계)을 두 그림에서 찾아 그 차이를 앞쪽의 두께로 쓴다. 발목 아래는
# 건너편 신발이 섞여서 찾을 수 없으므로 NEAR_Z[0]의 값을 그대로 쓴다. (사용자의 판정: 발목 위가 앞으로
# 튀어나와서 발목이 부러진 사람 같다. 윤곽으로 재면 발목 위의 앞쪽 두께가 2~4 cm로 부풀었다)
from analyze import near_leg_front
NEAR_Z = (0.18, 0.46)
zq = np.array([r["z"] for r in side])
nb, _ = near_leg_front(b2, "left", zq)
nc, _ = near_leg_front(c2, "left", zq)
fe = nb / b2.S - nc / c2.S
ok = (zq >= NEAR_Z[0]) & (zq <= NEAR_Z[1]) & np.isfinite(fe)
from scipy.ndimage import median_filter
fe_ok = median_filter(fe[ok], size=5, mode="nearest")
for r, z in zip(side, zq):
    if z > NEAR_Z[1]: continue
    r["front_union"] = r["front"]
    r["front"] = round(float(np.interp(z, zq[ok], fe_ok)), 4)
out["side"] = side


# 색: 다리 위의 화소를 바지(갈색), 각반(회색), 신발(붉은 갈색 가죽), 튜닉(파랑)으로 나눠 높이마다 센다
def classify(v):
    rgb = v.rgb.astype(float)
    r, g, bl = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(-1); mn = rgb.min(-1); sat = (mx - mn) / np.maximum(mx, 1)
    blue = v.mask & (bl > r + 20)
    grey = v.mask & (sat < 0.12) & (mx < 170) & ~blue
    brown = v.mask & (r > bl + 15) & ~blue & ~grey
    return blue, grey, brown


def bands(v, cx):
    blue, grey, brown = classify(v)
    rows = []
    for z in np.arange(0.0, 0.80, 0.005):
        rr = int(round(v.row(z)))
        if rr >= v.mask.shape[0]: continue
        seg = slice(int(cx - 0.25 * v.S), int(cx + 0.25 * v.S))
        n = v.mask[rr, seg].sum()
        if n == 0: continue
        rows.append([round(z, 3), round(grey[rr, seg].sum() / n, 3), round(brown[rr, seg].sum() / n, 3), round(blue[rr, seg].sum() / n, 3)])
    return rows


out["bands_front"] = bands(c, cxc)
out["bands_side"] = bands(c2, c2.mask.shape[1] / 2)


def first(rows, k, thr, top_down=True):
    rr = rows[::-1] if top_down else rows
    for row in rr:
        if row[k] > thr: return row[0]


for nm in ("bands_front", "bands_side"):
    rows = out[nm]
    # 각반의 위 끝: 위에서 내려오며 회색이 반을 넘는 첫 높이. 신발의 위 끝: 아래에서 올라가며 회색이 반을 넘기 전의 높이
    top = first(rows, 1, 0.5)
    shoe = None
    for row in rows:
        if row[1] > 0.5: shoe = row[0]; break
    hem = first(rows, 3, 0.05)
    print(nm, "각반 위 끝", top, "신발 위 끝(각반이 시작하는 높이)", shoe, "튜닉 아랫단 아래 끝", hem)
    out[nm + "_marks"] = {"legging_top": top, "legging_bottom": shoe, "hem_low": hem}


# 색의 중앙값 (sRGB)
def med(v, m, z0, z1):
    r0, r1 = int(v.row(z1)), int(v.row(z0))
    sel = m[r0:r1]
    return [int(x) for x in np.median(v.rgb[r0:r1][sel], axis=0)]


blue, grey, brown = classify(c)
out["color_trousers"] = med(c, brown, 0.52, 0.66)
out["color_leggings"] = med(c, grey, 0.20, 0.45)
json.dump(out, open(sys.argv[1], "w"), indent=0)
print("바지", out["color_trousers"], "각반", out["color_leggings"])
for rec in front[::5]:
    print("F z=%.2f  R out %.3f in %.3f | L out %.3f in %.3f" % (rec["z"], rec["R"]["out"], rec["R"]["in"], rec["L"]["out"], rec["L"]["in"]))
for rec in side[::5]:
    print("S z=%.2f  front %.3f back %.3f  (body %.3f cloth %.3f)" % (rec["z"], rec["front"], rec["back"], rec["body_w"], rec["cloth_w"]))
