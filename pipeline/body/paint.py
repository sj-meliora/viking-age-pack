"""paint.py: 몸 전체의 그림(limb)을 세 장의 그림(앞, 왼쪽 옆, 뒤)에서 바탕 메시의 UV 위에 칠한다.

쓰는 법: python3 pipeline/body/paint.py pipeline/body/lady.json <작업 폴더>
읽는 것: <작업 폴더>/shape.npz (그림에 맞춘 T 자세의 몸 'fitted'), see.npz (그림의 축척과 윤곽, 머리카락), glb의 머리(경계의 살빛)
결과: <작업 폴더>/limb.png, paint-check.jpg

1. UV 공간에서 화소마다 몸 위의 점과 법선을 구한다(바탕 메시의 UV, 삼각형으로 나눈 사각형).
2. 그 점을 그림마다 비춰 본다. 그림의 시선과 마주 보는 정도(법선)로 섞고, 가려진 점(깊이 버퍼)과 머리카락이 덮은 점은 쓰지 않는다.
   오른쪽 옆의 그림은 없으므로 왼쪽 옆의 그림을 좌우로 뒤집어 쓴다.
3. 그림에 없는 곳(겨드랑이, 머리카락 밑, 발바닥)은 둘레의 색으로 채운다(피라미드로 밀고 당기기).
4. 그림에 구워진 명암(스튜디오의 빛)은 게임의 빛과 겹치므로, 살의 큰 밝기 변화를 고르게 편다.
5. 목의 경계에서는 머리(0.1.102의 살 아틀라스)의 살빛으로 이어지게 한다.
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(__file__))
import common as C
from shape import Template


def tri_uv(tp):
    """바탕 메시의 사각형을 삼각형으로: 점 번호(N, 3)와 UV 번호(N, 3)"""
    f, ft = tp.f, tp.ft; T, Tt = [], []
    for q, qt in zip(f, ft):
        if q[3] < 0 or q[3] == q[2]: T.append(q[:3]); Tt.append(qt[:3])
        else: T += [q[[0, 1, 2]], q[[0, 2, 3]]]; Tt += [qt[[0, 1, 2]], qt[[0, 2, 3]]]
    return np.array(T), np.array(Tt)


def raster(P2, tris, W, H, values=None, depth=None):
    """2D 삼각형들을 화소 격자에 그린다. 화소마다 삼각형 번호와 무게중심 좌표를 낸다. depth를 주면 가까운(작은) 것을 남긴다"""
    tid = np.full((H, W), -1, np.int64); bary = np.zeros((H, W, 3), np.float32); zb = np.full((H, W), np.inf, np.float32)
    for k, t in enumerate(tris):
        a, b, c = P2[t]; x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int); x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0: continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12: continue
        l0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / d; l1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / d; l2 = 1 - l0 - l1
        inside = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        if not inside.any(): continue
        yy, xx = np.nonzero(inside); yy += y0; xx += x0
        if depth is not None:
            z = l0[inside] * depth[t[0]] + l1[inside] * depth[t[1]] + l2[inside] * depth[t[2]]
            near = z < zb[yy, xx]; yy, xx, z = yy[near], xx[near], z[near]; zb[yy, xx] = z
            sel = np.nonzero(inside)
            L = np.stack([l0[inside][near], l1[inside][near], l2[inside][near]], -1)
        else:
            L = np.stack([l0[inside], l1[inside], l2[inside]], -1)
        tid[yy, xx] = k; bary[yy, xx] = L
    return tid, bary, zb


def normals(V, tris):
    n = np.zeros_like(V); fn = np.cross(V[tris[:, 1]] - V[tris[:, 0]], V[tris[:, 2]] - V[tris[:, 0]])
    for k in range(3): np.add.at(n, tris[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def push_pull(img, w):
    """무게 w가 0인 화소를 둘레의 색으로 채운다(해상도를 반씩 줄였다가 되돌리며 채운다)"""
    if min(img.shape[:2]) <= 2: return img
    h, wd = img.shape[:2]; H2, W2 = (h + 1) // 2, (wd + 1) // 2
    pi = np.zeros((H2 * 2, W2 * 2, img.shape[2])); pw = np.zeros((H2 * 2, W2 * 2)); pi[:h, :wd] = img * w[..., None]; pw[:h, :wd] = w
    si = pi.reshape(H2, 2, W2, 2, -1).sum((1, 3)); sw = pw.reshape(H2, 2, W2, 2).sum((1, 3))
    low = push_pull(np.where(sw[..., None] > 0, si / np.maximum(sw, 1e-9)[..., None], 0), np.minimum(sw, 1.0))
    yy, xx = np.meshgrid((np.arange(h) + 0.5) / 2 - 0.5, (np.arange(wd) + 0.5) / 2 - 0.5, indexing="ij")   # 겹선형으로 되돌린다: 칸을 되풀이하면 채운 곳이 네모난 조각이 됐다
    up = np.stack([nd.map_coordinates(low[..., c], [yy, xx], order=1, mode="nearest") for c in range(low.shape[2])], -1)
    return img * w[..., None] + up * (1 - w[..., None])


def mesh_fill(V, T, tid, bary, col, w, hold=30.0):
    """본 화소의 색을 메시의 점에 모으고, 보지 못한 점은 이웃의 평균이 되게 풀어서 채운다(텍스처의 조각이 나뉘어도 색이 이어진다)"""
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import factorized
    n = len(V); m = w > 0; t = T[tid[m]]; b = bary[m] * w[m][:, None]; ws = np.zeros(n); cs = np.zeros((n, 3))
    for k in range(3):
        np.add.at(ws, t[:, k], b[:, k])
        for c in range(3): np.add.at(cs[:, c], t[:, k], b[:, k] * col[m][:, c])
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A = A + A.T; dg = np.asarray(A.sum(1)).ravel()
    a = hold * np.clip(ws / max(np.median(ws[ws > 0]), 1e-9), 0, 1); solve = factorized((diags(dg + a + 1e-6) - A).tocsc())
    x = np.stack([solve(a * cs[:, c] / np.maximum(ws, 1e-9)) for c in range(3)], 1)
    return (bary[..., :, None] * x[T[np.maximum(tid, 0)]]).sum(2)


def torso_mid(P, torso):
    """높이마다 몸통의 앞뒤 끝의 가운데(y). 몸을 도는 방위(앞 0도, 옆 90도, 등 180도)의 축이다"""
    zz = P[..., 2]; zs = np.round(zz[torso] / 0.01).astype(int); ys = P[..., 1][torso]; yc_t = {}
    for k in np.unique(zs):
        m = zs == k
        if m.sum() > 50: yc_t[k] = 0.5 * (np.percentile(ys[m], 1) + np.percentile(ys[m], 99))
    ks = np.array(sorted(yc_t)); return np.interp(zz / 0.01, ks, [yc_t[k] for k in ks])


def cup_hull(CH, P, torso, suit, st, saw):
    """윗도리의 컵을 볼록한 한 장으로 채운다. 앞 그림과 옆 그림이 컵의 바깥 끝을 다르게 그려서 컵 위쪽에 살빛이 V자로 파고들었고(방위 50~57도),
    어느 그림에도 없는 곳(옆 그림에서 T 자세의 손이 가린 컵의 뒤쪽 위)은 둘레에서 채워서 가장자리가 울퉁불퉁했다(사용자: "상식적으로", 12-27).
    몸을 도는 방위와 높이로 펼친 면에서, 그림이 수영복으로 본 컵 화소(saw)의 볼록 껍질 안을 수영복으로, 밖의 컵 화소는 살로 바꾼다. 끈은 건드리지 않는다"""
    from matplotlib.path import Path
    r = CH.get("disk", 4); disk = np.add.outer(np.arange(-r, r + 1) ** 2, np.arange(-r, r + 1) ** 2) <= r * r
    zz = P[..., 2]; yc = torso_mid(P, torso); add = np.zeros_like(suit); kill = np.zeros_like(suit)
    for sg in (1, -1):
        win = torso & (P[..., 0] * sg > 0) & (zz > CH["z"][0]) & (zz < CH["z"][1]) & (np.abs(P[..., 0]) < CH["x_max"]) & (P[..., 1] < CH["y_max"])
        th = np.degrees(np.arctan2(P[..., 0] * sg, -(P[..., 1] - yc)))
        cup = nd.binary_opening(suit & ~st & win, structure=disk); lab, n = nd.label(cup)
        if n == 0: continue
        size = np.bincount(lab.ravel()); size[0] = 0; cup = lab == size.argmax()
        pts = np.c_[th[cup & saw], zz[cup & saw] * 100]                            # 높이는 cm로(방위 1도는 옆구리에서 약 1.5 mm)
        from scipy.spatial import ConvexHull
        hv = pts[ConvexHull(pts).vertices]; inside = np.zeros_like(suit)
        q = np.c_[th[win], zz[win] * 100]; inside[win] = Path(hv).contains_points(q)
        a = inside & ~suit & ~st; k = win & cup & ~inside & ~saw
        add |= a; kill |= k
        print("  컵(%s): 볼록 껍질의 꼭짓점 %d, 수영복으로 채운 화소 %d, 살로 바꾼 화소 %d" % ("LR"[sg < 0], len(hv), a.sum(), k.sum()))
    return (suit | add) & ~kill, kill


def string_curves(ST, P, torso, suit, st):
    """몸을 도는 끈(윗도리의 띠, 아랫도리의 허리끈)을 매끈한 곡선으로 다시 칠한다. 그림마다 끈을 그린 높이가 달라서(엉덩이의 허리끈은 앞 그림과 옆 그림이
    5 cm 어긋났다), 그림의 화소를 옮기면 두 그림이 만나는 곳에서 끈이 끊기거나 계단이 졌다(사용자: "옆구리의 수영복 띠는 끊어지면 안돼", 12-27).
    몸통의 가운데를 축으로 한 방위(앞 0도, 옆 90도, 등 180도)마다 그림들이 끈으로 본 화소의 높이를 모아, 방위에 대한 3차 곡선으로 맞춘다(어긋난 점은 덜어 낸다).
    곡선의 양 끝은 끈이 이어지는 천(컵, 아랫도리의 앞판과 뒤판)에 닿을 때까지 늘인다. 곡선에서 width_mm 안을 수영복으로 칠하고, 곡선 둘레 clear_mm 안의 옛 끈 화소는 지운다.
    엉덩이에서는 앞 그림의 끈이 앞판의 모서리에서, 옆 그림의 끈이 5 cm 아래에서 시작했다. 맞춘 곡선은 텍스처에 칠해진 앞판과 뒤판의 모서리를 잇는다"""
    r = ST.get("disk", 4); disk = np.add.outer(np.arange(-r, r + 1) ** 2, np.arange(-r, r + 1) ** 2) <= r * r
    thick = nd.binary_opening(suit & ~st, structure=disk)                         # 끈이 이어지는 천
    zz = P[..., 2]; band = np.zeros_like(suit); kill = np.zeros_like(suit); yc = torso_mid(P, torso)
    for c in ST["curves"]:
        for sg in (1, -1):
            side = torso & (P[..., 0] * sg > 0.01) & (zz > c["z"][0]) & (zz < c["z"][1])
            th = np.degrees(np.arctan2(P[..., 0] * sg, -(P[..., 1] - yc)))
            data = st & side & (th > c["deg"][0]) & (th < c["deg"][1])
            t, z = th[data], zz[data]; b = np.round(t / 3).astype(int); bt, bz, bw = [], [], []
            for k in np.unique(b):
                m = b == k
                if m.sum() >= 4: bt.append(np.median(t[m])); bz.append(np.median(z[m])); bw.append(np.sqrt(m.sum()))
            bt, bz, bw = map(np.array, (bt, bz, bw))
            if len(bt) < 5: print("  %s(%s): 끈으로 본 화소가 모자라 그대로 둠" % (c["name"], "LR"[sg < 0])); continue
            w = bw.copy()
            for _ in range(4):                                                      # 어긋난 점(가운데 끈, 매듭, 잘못 본 화소)을 덜어 내며 맞춘다
                co = np.polyfit(bt, bz, 3, w=w); res = np.abs(np.polyval(co, bt) - bz); w = bw * (res < max(3 * np.median(res), 0.008))
            lo, hi = bt[w > 0].min(), bt[w > 0].max()
            near = lambda a: side & (np.abs(th - a) < 1.5) & (np.abs(zz - np.polyval(co, a)) < 0.006)
            for _ in range(int(c.get("reach", 20) / 1.0)):                          # 앞쪽 끝을 천에 닿을 때까지 늘인다
                if (thick & near(lo)).any(): break
                lo -= 1.0
            for _ in range(int(c.get("reach", 20) / 1.0)):
                if c.get("end") is not None or (thick & near(hi)).any(): break
                hi += 1.0
            if c.get("end") is not None: hi = c["end"]
            on = side & (th >= lo) & (th <= hi); dz = np.abs(zz - np.polyval(co, th))
            new = on & (dz < c["width_mm"] / 2000) & ~thick
            wide = side & (th >= lo - 15) & (th <= hi + 5)                          # 그림이 다르게 그린 옛 끈(가는 수영복 화소)은 곡선 둘레에서 지운다. 천(굵은 수영복)은 남긴다
            old = wide & (dz < c["clear_mm"] / 1000) & (st | suit) & ~thick & ~new
            old = nd.binary_dilation(old, iterations=c.get("halo_px", 3)) & wide & ~thick & ~new   # 끈의 테두리(그림에서 살과 섞인 화소)도 지운다: 옅은 자국이 남았다
            band |= new; kill |= old
            print("  %s(%s): 방위 %.0f~%.0f도, 높이 %.3f~%.3f m, 맞춘 점 %d/%d, 새로 칠한 화소 %d, 지운 옛 끈 화소 %d" % (c["name"], "LR"[sg < 0], lo, hi,
                  np.polyval(co, np.linspace(lo, hi, 50)).min(), np.polyval(co, np.linspace(lo, hi, 50)).max(), (w > 0).sum(), len(bt), new.sum(), old.sum()))
    suit = (suit & ~kill) | band; st = (st & ~kill) | band
    return suit, st, kill


def hand_skin(HS, col, P, arm, bn, nm):
    """손의 살 그림을 MakeHuman의 젊은 여성 살(CC0)에서 가져온다. T 자세 그림의 손은 앞과 뒤에서만 보여서, 손등에 엄지가 얼룩처럼 칠해지고 손톱과 손마디가 없었다.
    몸의 그림이 MakeHuman과 같은 텍스처 좌표를 쓰므로 화소를 그대로 옮기고, 색은 우리 아래팔의 살빛에 맞춘다.
    HS(설정의 paint.hands): skin(손만 잘라 둔 그림), box(그 그림이 2048 칸의 살 그림에서 놓인 자리), blend(m, 손목에서 잰 자리: 아래팔 쪽 끝의 아래 5 cm에서 살빛을 재고, 두 값의 사이보다 손 쪽을 칠한다), match(m, 이음매의 색을 재는 폭과 손 쪽으로 옅어지는 길이), detail(무늬의 세기), tone(손을 아래팔보다 밝게 하는 비)"""
    N = len(col); k = N / 2048; x0, y0, x1, y1 = [int(round(v * k)) for v in HS["box"]]
    src = np.zeros_like(col); im = Image.open(C.at(HS["skin"])).convert("RGB").resize((x1 - x0, y1 - y0), Image.LANCZOS); src[y0:y1, x0:x1] = np.asarray(im, np.float32)
    for s, sg in (("L", 1), ("R", -1)):
        W, F = (bn["rest"][nm.index(j + "." + s)][:3, 3] for j in ("hand", "forearm")); ax = (W - F) / np.linalg.norm(W - F); a = (P - W) @ ax      # 손목에서 손끝 쪽으로 잰 거리
        side = arm & (P[..., 0] * sg > 0); lo, hi = HS["blend"]; x = np.clip((a - lo) / (hi - lo), 0, 1); w = np.where(side & (src.sum(-1) > 0), x * x * (3 - 2 * x), 0.0)
        fore = side & (a > lo - 0.05) & (a < lo); hand = side & (a > 0.005) & (a < 0.10) & (src.sum(-1) > 0)
        if not fore.any() or not hand.any(): continue
        t, m = np.median(col[fore], 0), np.median(src[hand], 0); new = t * HS.get("tone", 1.0) * np.maximum(src / np.maximum(m, 1), 1e-3) ** HS.get("detail", 1.0)
        # 손목의 이음매: 손의 텍스처는 손목에서 끊어진다. 손목 둘레의 각도마다 이음매 아래 아래팔의 색을 재서, 손 쪽으로 가며 옅어지게 맞춘다
        on = side & (src.sum(-1) > 0) & (w > 0); a0 = np.percentile(a[on], 0.5); mt = HS.get("match", [0.012, 0.07]); e1 = np.cross(ax, [0.0, 1.0, 0.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        th = np.arctan2((P - W) @ e2, (P - W) @ e1); below = side & ~on & (a > a0 - 0.03) & (a < a0 + mt[0]); above = on & (a < a0 + mt[0]); B = 36; rows = []
        for sel, c in ((below, col), (above, new)):
            i = ((th[sel] + np.pi) / (2 * np.pi) * B).astype(int) % B; n = np.bincount(i, minlength=B).astype(float); m3 = np.stack([np.bincount(i, c[sel][:, q], B) for q in range(3)], 1)
            g = lambda v: nd.gaussian_filter1d(v, 1.5, axis=0, mode="wrap"); rows.append(g(m3) / np.maximum(g(n), 1e-6)[:, None])
        ratio = np.clip(rows[0] / np.maximum(rows[1], 1), 0.6, 1.7); u = (th + np.pi) / (2 * np.pi) * B - 0.5; i0 = np.floor(u).astype(int); fr = (u - i0)[..., None]
        rr = ratio[i0 % B] * (1 - fr) + ratio[(i0 + 1) % B] * fr; fd = np.clip(1 - (a - a0) / mt[1], 0, 1); fd = (fd * fd * (3 - 2 * fd))[..., None]
        new = np.where(on[..., None], new * rr ** fd, new)
        w = np.where(on, 1.0, 0.0)                                              # 손의 텍스처 안은 모두 새 살로 덮는다
        print("손목 %s: 이음매가 관절에서 %.1f cm, 아래팔과 손의 밝기 비 %.2f~%.2f" % (s, a0 * 100, ratio.mean(1).min(), ratio.mean(1).max()))
        col = np.where(w[..., None] > 0, col * (1 - w[..., None]) + new * w[..., None], col)
        far, near = nd.distance_transform_edt(w < 0.5, return_indices=True); rim = ~arm & (far > 0) & (far <= HS.get("bleed_px", 8))      # 칠한 곳의 바깥 테두리도 같은 색으로: 게임이 화소를 섞을 때 갈색이 번지지 않게
        col = np.where(rim[..., None], col[near[0], near[1]], col)
        print("손 %s의 살 그림을 옮김: 화소 %d, 아래팔의 살빛 (%.0f, %.0f, %.0f)에 맞춤" % (s, (w > 0).sum(), *t))
    return col


def main(cfg_path, out):
    cfg = C.config(cfg_path); Pt = cfg["paint"]; N = Pt["size"]
    tp = Template.of(cfg); sh = np.load(os.path.join(out, "shape.npz")); see = np.load(os.path.join(out, "see.npz"))
    import head as HD
    hp = HD.head_parts(cfg, out); dn = np.load(os.path.join(out, "down.npz"))
    z = np.load(C.at(cfg["shape"]["template"])); tp.uv, tp.ft = z["uv"], z["ft"]
    tp.f, tp.ft = tp.f[hp["limb_quads"]], tp.ft[hp["limb_quads"]]                 # 몸의 그림이 맡는 사각형만 칠한다
    V = sh["fitted"]; T, Tt = tri_uv(tp); Nv = normals(V, T); Vd = dn["v"]
    uv = tp.uv * [N, N]; uv[:, 1] = N - uv[:, 1]                               # 그림의 화소 좌표 (v는 아래로)
    tid, bary, _ = raster(uv, Tt, N, N); has = tid >= 0
    tt = T[np.maximum(tid, 0)]; P = (bary[..., :, None] * V[tt]).sum(2); Pd = (bary[..., :, None] * Vd[tt]).sum(2); Nn = (bary[..., :, None] * Nv[tt]).sum(2); Nn /= np.maximum(np.linalg.norm(Nn, axis=-1, keepdims=True), 1e-9)
    print("UV에 칠할 화소 %d개 (%.0f%%)" % (has.sum(), 100 * has.mean()))
    # 팔(위팔, 아래팔, 손)의 화소: 옆 그림에서는 카메라 쪽으로 뻗은 팔이 어깨와 가슴을 가린다
    bn = np.load(os.path.join(out, "bones.npz")); nm = [str(x) for x in bn["names"]]
    armb = np.array([any(n.startswith(p) for p in ("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky")) for n in nm])
    arm_v = (bn["w"] * armb[bn["j"].astype(int)]).sum(1); arm_t = arm_v[T].min(1) > 0.5
    arm_px = arm_v[T].max(1)[np.maximum(tid, 0)] > 0.5
    acc = np.zeros((N, N, 3)); wsum = np.zeros((N, N)); fb_skin = np.zeros((N, N)); accn = np.zeros((N, N, 3)); wn_sum = np.zeros((N, N))
    ST = Pt.get("strings"); ws_str = np.zeros((N, N)); st = np.zeros((N, N), bool)    # 그림마다 몸 위의 가는 끈으로 본 몫
    EV = Pt.get("suit_even"); ev_target = None
    HE = Pt.get("hair_edge"); hidden = np.zeros((N, N))                         # 뒤 그림에서 머리카락(과 그 둘레)이 가린 몫
    for view, mirror in (("front", False), ("back", False), ("left", False), ("left", True)):    # 앞과 뒤를 먼저 본다: 옆 그림은 그 둘이 살로 본 곳에 수영복을 칠하지 않는다
        img = np.asarray(Image.open(C.at(cfg["pictures"][view])).convert("RGB"), np.float32); H, W = img.shape[:2]
        cal = see["cal." + view]; ok = see["mask." + view] & ~see["hair." + view]
        ok = nd.binary_erosion(ok, iterations=Pt["edge_px"])                   # 윤곽의 가장자리(배경이 섞인 화소)는 쓰지 않는다
        Vm = V * [-1, 1, 1] if mirror else V                                     # 오른쪽 옆: 몸을 좌우로 뒤집어 왼쪽 그림에 비춘다
        vd = C.VIEW_DIR[view]; P2 = C.to_pixel(view, Vm, cal)
        _, _, zb = raster(P2, T[:, ::-1] if mirror else T, W, H, depth=Vm @ vd)
        Pm = P * [-1, 1, 1] if mirror else P; Nm = Nn * [-1, 1, 1] if mirror else Nn
        q = C.to_pixel(view, Pm.reshape(-1, 3), cal).reshape(N, N, 2); xi = np.clip(q[..., 0].astype(int), 0, W - 1); yi = np.clip(q[..., 1].astype(int), 0, H - 1)
        seen = has & (np.abs((Pm @ vd) - zb[yi, xi]) < Pt["depth_tol"]) & ok[yi, xi]
        if ST:
            # 몸 위의 가는 끈(윗도리의 띠가 옆구리를 돌아 등으로 가는 끈, 아랫도리의 허리끈, 가운데 끈): 수영복과 살의 판정은 둘레의 몫으로 흐리고
            # 가는 것을 지워서 3~4화소 폭의 끈이 끊어졌다(사용자: "옆구리의 수영복 띠는 끊어지면 안돼", 12-27). 끈은 그림의 화소에서 따로 찾아 판정한다
            npx = (img.mean(-1) < Pt["suit_lum"]) & (img[..., 2] > img[..., 0])
            bs = npx & ~nd.binary_opening(npx, iterations=ST["px"])
            if view == "left": bs &= ~nd.binary_dilation((img.mean(-1) > 238) | see["hair." + view], iterations=Pt["body_string"])   # 배경이나 머리카락 곁의 끈은 늘어진 끈이다
            bs = nd.binary_dilation(bs, iterations=ST["grow"]).astype(np.float32)
            bss = nd.map_coordinates(bs, [q[..., 1] - 0.5, q[..., 0] - 0.5], order=1, mode="constant") > 0.5
        if view == "left":                                                        # 카메라 쪽 팔이 그림에서 가리는 곳(조금 넓혀서)은 팔이 아닌 살에 쓰지 않는다
            near = arm_t & ((Vm[T][:, :, 0].mean(1)) > 0)
            cover = raster(P2, T[near], W, H)[0] >= 0; cover = nd.binary_dilation(cover, iterations=Pt["arm_px"])
            seen &= ~cover[yi, xi] | arm_px
            seen &= ~arm_px                                                       # 팔은 옆 그림에서 끝만 보인다(카메라 쪽으로 뻗었다). 팔은 앞과 뒤 그림으로만 칠한다
            thin = (img.mean(-1) < Pt["suit_lum"]) & (img[..., 2] > img[..., 0]); thin &= ~nd.binary_opening(thin, iterations=Pt["string_px"])
            if Pt.get("body_string"):                                             # 몸 위에 놓인 끈(윗도리의 띠가 옆구리를 돌아 등으로 가는 끈, 아랫도리의 허리끈)은 남긴다:
                thin &= nd.binary_dilation((img.mean(-1) > 238) | see["hair." + view], iterations=Pt["body_string"])   # 배경이나 머리카락에서 이 화소 안에 있는 끈만 늘어진 끈이다
            seen &= ~nd.binary_dilation(thin, iterations=2)[yi, xi]              # 옆 그림의 늘어진 끈은 몸에 칠하지 않는다
        if mirror: seen &= P[..., 0] < 0
        elif view == "left": seen &= P[..., 0] > 0
        facing = np.clip(-(Nm @ vd), 0, 1) ** Pt["facing_pow"]
        col = np.stack([nd.map_coordinates(img[..., c], [q[..., 1] - 0.5, q[..., 0] - 0.5], order=1, mode="nearest") for c in range(3)], -1)
        navy = (col.mean(-1) < Pt["suit_lum"]) & (col[..., 2] > col[..., 0])
        if view == "left":                                                        # 옆 그림의 수영복 앞판은 비스듬히 비쳐서 엉덩이 옆의 살에 얹혔다(앞 그림은 살로 본다)
            seen &= ~(navy & (fb_skin > facing * Pt["side_suit_yield"]))          # 앞이나 뒤 그림이 그 자리를 옆 그림보다 정면으로 보면서 살로 볼 때만 뺀다
        wv = np.where(seen, facing, 0.0)
        if HE and view in HE["px"]:
            # 머리카락 표시는 굵은 머리채만 덮어서, 그 밖으로 삐져나온 가는 가닥과 그늘이 등의 살에 노란 줄과 갈색 얼룩으로 칠해졌다. 게임에서 고개를 돌리거나
            # 걸으면 머리채 밑에서 그 얼룩이 드러났다(12-28). 표시에서 px 화소까지 빼고, feather 화소에 걸쳐 그림의 살로 넘어간다
            hd = nd.distance_transform_edt(~see["hair." + view]); wh = np.clip((hd - HE["px"][view]) / HE["feather"], 0, 1); wv = wv * wh[yi, xi]
            if view == "back": hidden = np.where(has & ((Nm @ vd) < 0), 1 - wh[yi, xi], 0)
        SE = Pt.get("side_suit_edge")
        if view == "left" and SE:
            # 천의 가장자리는 남색과 살이 섞여 남색의 문턱을 넘는다. 천만 빼면 그 몇 화소가 골반 앞에 가는 검은 선으로 남았다(12-28). 천에서 px 화소까지 빼고,
            # 그 밖의 feather 화소에 걸쳐 앞 그림에서 옆 그림으로 부드럽게 넘어간다. 가는 끈의 곁(string 화소)은 건드리지 않는다(허리끈의 곡선이 달라졌다)
            nv = (img.mean(-1) < Pt["suit_lum"]) & (img[..., 2] > img[..., 0]); thin = nv & ~nd.binary_dilation(nd.binary_opening(nv, iterations=4), iterations=1)
            lab, n = nd.label(thin, structure=np.ones((3, 3))); big = np.bincount(lab.ravel()) >= SE["string_min"]; big[0] = False; line = big[lab]   # 앞판의 뾰족한 끝은 가늘어도 끈이 아니다
            si = np.clip(1 - (nd.distance_transform_edt(~(nv & ~line)) - SE["px"]) / SE["feather"], 0, 1) * np.clip(nd.distance_transform_edt(~line) / SE["string"] - 1, 0, 1)
            sc = np.clip(2 * fb_skin / np.maximum(facing * Pt["side_suit_yield"], 1e-6) - 1, 0, 1); wv = wv * (1 - si[yi, xi] * sc)
        if EV:
            # 컵의 천: 그림마다 빛을 받은 쪽이 달라서, 앞 그림이 끝나고 옆 그림이 이어받는 57도 둘레에 세로 명암 경계가 섰다(앞 그림의 남색 밝기 50대, 옆 그림 20~30대, 12-27).
            # 그림마다 자기가 본 컵 화소만으로 큰 명암과 색을 재서(빛깔마다 가중 평균으로 흐림) 같은 색으로 맞춘 뒤 섞는다. 옆 그림의 남색이 더 파래서 밝기만 맞추면 색의 경계가 남았다.
            # 잔결은 남는다. 그림자는 게임의 빛이 다시 드리운다
            ev = has & (P[..., 2] > EV["z"][0]) & (P[..., 2] < EV["z"][1]) & (np.abs(P[..., 0]) < EV["x_max"]) & (P[..., 1] < EV["y_max"]) & navy & (wv > 0)
            if ev.any():
                den = nd.gaussian_filter(np.where(ev, wv, 0.0), EV["sigma"])
                low = np.stack([nd.gaussian_filter(np.where(ev, col[..., c] * wv, 0.0), EV["sigma"]) for c in range(3)], -1) / np.maximum(den, 1e-9)[..., None]
                if ev_target is None: ev_target = np.median(col[ev], 0)                      # 맞출 색: 처음 보는 그림(앞 그림)이 본 컵의 가운데 값
                g = np.where(ev[..., None], (ev_target / np.maximum(low, 1.0)) ** EV["power"], 1.0); col = col * g
                print("  %s%s: 컵의 큰 명암과 색을 (%.0f, %.0f, %.0f)에 맞춤 (화소 %d, 밝기의 배율 %.2f~%.2f)" % (view, "(뒤집음)" if mirror else "", *ev_target, ev.sum(), g[ev].mean(-1).min(), g[ev].mean(-1).max()))
        if view in ("front", "back"): fb_skin = np.maximum(fb_skin, np.where(navy, 0.0, wv))
        acc += col * wv[..., None]; wsum += wv
        wn = wv * navy; accn += col * wn[..., None]; wn_sum += wn                  # 그림마다 수영복으로 본 몫을 따로 모은다
        if ST: ws_str += wv * bss
        print("  %s%s: 비친 화소 %d개" % (view, "(뒤집음)" if mirror else "", (wv > 0).sum()))
    col = np.where(wsum[..., None] > 0, acc / np.maximum(wsum, 1e-9)[..., None], 0); conf = np.clip(wsum / Pt["sure"], 0, 1)
    # 살과 수영복: 수영복은 짙은 남색이다
    SV = Pt.get("suit_vote")
    if SV:
        # 그림마다의 판정을 무게로 나눠 가진다(수영복의 몫). 어느 그림에도 없는 곳(앞 그림은 비스듬하고, 옆 그림은 T 자세의 팔이 가린 윗도리의 바깥 끝)은
        # 둘레의 몫으로 채운다. 전에는 그런 곳을 모두 살로 채워서, 앞 그림이 칠한 윗도리와 옆 그림이 칠한 윗도리 사이가 살로 갈라져 보였다
        # (사용자: 겨드랑이 옆 윗도리의 가장자리가 들쭉날쭉하다, 12-27). 판정의 몫은 SV["sigma"] 화소로 펴서 가장자리를 고르게 한다
        seen_any = wsum > 0; vote = np.where(seen_any, wn_sum / np.maximum(wsum, 1e-9), 0.0)
        vote = push_pull(vote[..., None], seen_any.astype(float))[..., 0]; hf = has.astype(float)
        vote = nd.gaussian_filter(vote * hf, SV["sigma"]) / np.maximum(nd.gaussian_filter(hf, SV["sigma"]), 1e-6)
        suit = nd.binary_opening(has & (vote > SV["at"]), iterations=1); ws = wsum - wn_sum
        hole, nh = nd.label(nd.binary_fill_holes(suit) & ~suit); size = np.bincount(hole.ravel())      # 수영복 안의 작은 구멍(옆 그림의 수영복을 앞 그림의 살 때문에 뺀 자리)은 메운다
        small = (size < SV["hole_px"]); small[0] = False; suit |= small[hole]
        if ST:
            st = has & seen_any & (ws_str / np.maximum(wsum, 1e-9) > ST["at"]) & ~suit
            lab, n = nd.label(st, structure=np.ones((3, 3))); size = np.bincount(lab.ravel()); keep = size >= ST["min_px"]; keep[0] = False
            st = keep[lab]; suit |= st; print("몸 위의 가는 끈으로 본 화소 %d (덩이 %d)" % (st.sum(), keep.sum()))
        kill = np.zeros((N, N), bool)
        if ST and ST.get("curves"): suit, st, kill = string_curves(ST, P, has & ~arm_px, suit, st)
        if Pt.get("cup_hull"):
            suit, k2 = cup_hull(Pt["cup_hull"], P, has & ~arm_px, suit, st, wn_sum > 0.05 * Pt["sure"]); kill |= k2
        col = np.where(suit[..., None], accn / np.maximum(wn_sum, 1e-9)[..., None], (acc - accn) / np.maximum(ws, 1e-9)[..., None])   # 수영복은 수영복으로 본 색만, 살은 살로 본 색만 섞는다
        conf = np.clip(np.where(suit, wn_sum, ws) / Pt["sure"], 0, 1); skin = has & ~suit & (ws > 0); lum = col.mean(-1)
        conf = np.where(kill, 0.0, conf); skin &= ~kill                          # 지운 옛 끈 화소는 둘레의 살빛으로 채운다
        print("수영복의 판정: 그림에 없던 곳 중 수영복으로 채운 화소 %d, 살 %d" % ((suit & ~seen_any).sum(), (has & ~suit & ~seen_any).sum()))
    else:
        lum = col.mean(-1); suit = (wsum > 0) & (lum < Pt["suit_lum"]) & (col[..., 2] > col[..., 0])
        suit = nd.binary_opening(suit, iterations=1); skin = (wsum > 0) & ~suit
    # 구워진 명암을 편다: 살의 밝기를 크게 흐린 것으로 나누고 살 전체의 가운데 밝기를 곱한다
    sl = np.where(skin, lum, 0); sw = skin.astype(float)
    low = nd.gaussian_filter(sl, Pt["shade_sigma"]) / np.maximum(nd.gaussian_filter(sw, Pt["shade_sigma"]), 1e-6)
    mid = np.median(lum[skin]); gain = (mid / np.maximum(low, 1)) ** Pt["flatten"]
    col = np.where(skin[..., None], col * gain[..., None], col)
    # 살빛의 큰 얼룩(허벅지와 등이 붉고 배가 노란 것)도 편다: 밝기로 나눈 색의 비를 크게 흐려서, 살 전체의 가운데 색 쪽으로 옮긴다
    lum2 = np.maximum(col.mean(-1, keepdims=True), 1); chro = col / lum2
    low_c = np.stack([nd.gaussian_filter(np.where(skin, chro[..., c], 0), Pt["shade_sigma"]) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(sw, Pt["shade_sigma"]), 1e-6)[..., None]
    mid_c = np.median(chro[skin], 0); fix = (mid_c / np.maximum(low_c, 1e-3)) ** Pt["chroma_flatten"]
    col = np.where(skin[..., None], col * fix, col)
    # 겨드랑이: T 자세의 그림에 짙게 구워진 그늘(빛을 등진 오른쪽이 더 짙다)을 둘레의 살빛까지 밝힌다. 팔을 내리면 그 그늘이 위팔과 옆구리에 갈색 띠로 보였다
    A = Pt["armpit"]; bnm = [str(x) for x in bn["names"]]; lum = col.mean(-1); wz = np.zeros((N, N))
    for s in "LR":
        c = bn["rest"][bnm.index("upper_arm." + s)][:3, 3] + [0, -A["forward"], -A["below"]]; d = np.linalg.norm(P - c, axis=-1)
        x = np.clip(1 - d / A["radius"], 0, 1); wz = np.maximum(wz, x * x * (3 - 2 * x))
    lowS = nd.gaussian_filter(np.where(skin, lum, 0), A["sigma"]) / np.maximum(nd.gaussian_filter(skin.astype(float), A["sigma"]), 1e-6)
    g = np.clip(mid / np.maximum(lowS, 1), 1, A["max_gain"]) ** wz
    col = np.where(skin[..., None], col * g[..., None], col)
    chro = col / np.maximum(col.mean(-1, keepdims=True), 1)                       # 밝히면 갈색 그늘이 주황빛으로 남는다: 색의 비도 같은 폭으로 살 전체의 가운데 색 쪽으로 편다
    low_c = np.stack([nd.gaussian_filter(np.where(skin, chro[..., c], 0), A["sigma"]) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(skin.astype(float), A["sigma"]), 1e-6)[..., None]
    col = np.where(skin[..., None], col * (mid_c / np.maximum(low_c, 1e-3)) ** wz[..., None], col)
    print("겨드랑이의 구워진 그늘을 밝힘: 가장 크게 %.2f배 (화소 %d)" % (g[skin].max(), (skin & (g > 1.02)).sum()))
    # 정한 자리의 구워진 그늘과 얼룩(옆 그림의 골반 앞에 멍처럼 짙은 자리, 12-28): 좌우 같은 자리에서 살의 큰 명암과 색을 살 전체의 가운데로 편다. 잔결은 남는다
    for E in Pt.get("even_spots", []):
        wz = np.zeros((N, N))
        for sg in (1, -1):
            x = np.clip(1 - np.linalg.norm((P - np.array(E["at"]) * [sg, 1, 1]) / np.array(E["radius"]), axis=-1), 0, 1); x = np.clip(x * 2, 0, 1); wz = np.maximum(wz, x * x * (3 - 2 * x))
        den = np.maximum(nd.gaussian_filter(skin.astype(float), E["sigma"]), 1e-6)
        lowE = np.stack([nd.gaussian_filter(np.where(skin, col[..., c], 0), E["sigma"]) for c in range(3)], -1) / den[..., None]
        g = np.clip(mid * mid_c / np.maximum(lowE, 1), 1 / E["max_gain"], E["max_gain"]) ** wz[..., None]
        col = np.where(skin[..., None], col * g, col); print("%s의 얼룩을 폄: 배율 %.2f~%.2f" % (E["name"], g[skin].min(), g[skin].max()))
    # 그림에 없는 곳은 살빛으로 채운다 (수영복 화소는 채우는 데 쓰지 않는다). 짙은 그늘의 화소는 덜 믿는다: 겨드랑이와 윗도리 옆의 그늘이 채운 곳으로 번졌다
    fillw = np.where(skin, conf, 0) ** 0.5 * np.clip(col.mean(-1) / mid, 0, 1) ** Pt["fill_dark_pow"]
    filled = push_pull(np.where(skin[..., None], col, 0), fillw)
    if HE:                                                                       # 머리채 밑의 등: 텍스처에서 채우면 조각의 경계(등의 가운데 선, 어깨뼈 위의 호)가 색의 선으로 남아서, 몸의 겉에서 이어 채운다
        mf = mesh_fill(V, T, tid, bary, col, np.where(has, fillw, 0)); sg = HE["feather"] / 4; t = np.clip(nd.gaussian_filter(hidden, sg) / np.maximum(nd.gaussian_filter(has.astype(float), sg), 1e-3), 0, 1)[..., None]
        filled = np.where(has[..., None], filled * (1 - t) + mf * t, filled); print("머리채 밑의 등을 몸의 겉에서 이어 채움: 화소 %d" % (hidden > 0.5).sum())
    col = np.where((conf[..., None] > 0) & (suit[..., None] | skin[..., None]), col * conf[..., None] + filled * (1 - conf[..., None]), filled)
    if SV:
        sok = (suit & (wn_sum > 0)).astype(float); scol = push_pull(np.where(sok[..., None] > 0, accn / np.maximum(wn_sum, 1e-9)[..., None], 0), sok)
        col = np.where(suit[..., None], np.where((wn_sum > 0)[..., None], accn / np.maximum(wn_sum, 1e-9)[..., None], scol), col)
    else: col = np.where(suit[..., None], np.where(wsum[..., None] > 0, acc / np.maximum(wsum, 1e-9)[..., None], col), col)
    BZ = Pt.get("band_zone")
    if BZ:
        # 윗도리의 띠 밑: 그림에는 띠 바로 밑에 짙은 그늘과 스튜디오 빛이 밝게 비친 살이 함께 구워져 있어서, 게임에서 검은 톱니와 밝은 얼룩으로 보였다(12-27).
        # 띠에서 BZ["px"] 화소 안의 살을 그 바깥(더 밑)의 살빛으로 다시 칠한다. 가슴 밑의 높이(z)와 앞과 옆(y)에서만 한다
        box = (P[..., 2] > BZ["z"][0]) & (P[..., 2] < BZ["z"][1]) & (P[..., 1] < BZ["y_max"]) & (np.abs(P[..., 0]) < BZ["x_max"])
        if BZ.get("smooth_mm"):
            # 띠의 아래 끝이 게임에서 계단처럼 보였다. 컵 밑에서는 텍스처 좌표가 삼각형마다 크게 꺾여 있어서, 텍스처에서 고른 경계도 몸 위에서는 계단이 된다(12-27, 격자로 확인).
            # 그래서 경계를 몸의 3차원 자리에서 다듬는다: 화소를 1 mm 칸에 모아 흐린 뒤 다시 읽는다
            wide = nd.binary_dilation(box, iterations=BZ["px"]) & (P[..., 2] < BZ["z"][1] + BZ["smooth_z"]) & has
            r = BZ["strap_px"]; disk = np.add.outer(np.arange(-r, r + 1) ** 2, np.arange(-r, r + 1) ** 2) <= r * r
            thick = nd.binary_opening(suit, structure=disk)                       # 가는 끈(가운데 끈, 옆구리를 도는 끈)은 다듬지 않는다: 흐리면 끊어졌다
            lab, n = nd.label(suit & ~thick); size = np.bincount(lab.ravel()); strap = (size >= BZ["strap_min"]); strap[0] = False
            Pm = P[wide]; vox = 0.001; lo = Pm.min(0) - 0.01; ix = np.floor((Pm - lo) / vox).astype(int); shp = tuple(ix.max(0) + 12)
            a3 = np.zeros(shp, np.float32); w3 = np.zeros(shp, np.float32); np.add.at(a3, tuple(ix.T), thick[wide].astype(np.float32)); np.add.at(w3, tuple(ix.T), 1.0)
            s3 = BZ["smooth_mm"]; a3 = nd.gaussian_filter(a3, s3); w3 = nd.gaussian_filter(w3, s3)
            fv = thick.astype(np.float32); fv[wide] = a3[tuple(ix.T)] / np.maximum(w3[tuple(ix.T)], 1e-6); fv = np.where(strap[lab] | st, 1.0, fv)
            s2 = np.where(wide, fv > 0.5, suit) & has
            sok = (suit & (wn_sum > 0)).astype(float); scol = push_pull(np.where(sok[..., None] > 0, accn / np.maximum(wn_sum, 1e-9)[..., None], 0), sok)
            col = np.where((s2 & ~suit)[..., None], scol, col); print("띠의 가장자리를 다듬음: 수영복이 된 화소 %d, 살이 된 화소 %d" % ((s2 & ~suit).sum(), (suit & ~s2).sum())); suit = s2
        near = nd.binary_dilation(suit, iterations=BZ["px"])
        soft = nd.gaussian_filter(box.astype(float), BZ["px"] / 2)                 # 구역의 위아래, 옆 끝에서도 원래 색으로 부드럽게 잇는다(곧은 경계선이 보였다)
        zone = has & ~suit & near & (soft > 0.02); ring = has & ~suit & ~near & nd.binary_dilation(zone, iterations=BZ["ring_px"])
        fz = push_pull(np.where(ring[..., None], col, 0), ring.astype(float))
        t = (np.clip((BZ["px"] - nd.distance_transform_edt(~suit)) / (BZ["blend"] * BZ["px"]), 0, 1) * np.clip(soft * 2, 0, 1))[..., None]   # 띠 가까이는 다시 칠한 색, 구역의 바깥 끝은 원래 색
        col = np.where(zone[..., None], col * (1 - t) + fz * t, col)
        if BZ.get("smooth_mm"):
            # 컵 위의 텍스처 칸은 갈비뼈 위보다 4배쯤 크다(약 2 mm, 바탕 메시의 UV가 가슴이 작은 몸에 맞춰져 있다). 경계의 칸은 3차원에서 다듬은 몫으로
            # 수영복과 살의 색을 섞어서, 게임이 칸 사이를 겹선형으로 이을 때 경계가 칸의 계단 대신 고른 선으로 보이게 한다
            al = np.clip((fv - 0.5) * BZ["edge_k"] + 0.5, 0, 1)[..., None]; tr = (wide & (al[..., 0] > 0) & (al[..., 0] < 1))[..., None]
            col = np.where(tr, al * np.where(suit[..., None], col, scol) + (1 - al) * fz, col)
            print("띠의 경계에서 색을 섞은 칸: %d" % tr.sum())
        print("윗도리의 띠 밑을 그 밑의 살빛으로 다시 칠함: 화소 %d" % zone.sum())
    # 목의 경계: 머리의 살빛(0.1.102의 살 아틀라스)으로 잇는다. 경계 안쪽 한 칸(살 밑에 깔리는 곳)은 아틀라스의 색 그대로다
    sk = hp["parts"]["skin"]; kt = sk["tri"][hp["skin_keep"]]; kv = np.unique(kt); kv = kv[(sk["pos"][kv, 2] < Pt["seam_top"])]
    atlas = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32); Ha, Wa = atlas.shape[:2]
    atlas = np.stack([nd.gaussian_filter(atlas[..., c], Pt["atlas_blur"]) for c in range(3)], -1)
    suv = sk["uv"][kv]; acol = atlas[np.clip((suv[:, 1] * Ha).astype(int), 0, Ha - 1), np.clip((suv[:, 0] * Wa).astype(int), 0, Wa - 1)]
    d, k = cKDTree(sk["pos"][kv]).query(Pd.reshape(-1, 3)); d = d.reshape(N, N); k = k.reshape(N, N)
    band = has & skin & (d < Pt["neck_blend"]) & (d > Pt["neck_blend"] * 0.4)
    band &= Nn[..., 1] < -Pt["ratio_front"]                                       # 목의 앞쪽에서만 잰다: 0.1.102의 목덜미는 머리카락 밑이라 아틀라스가 어둡고 노랗다
    ratio = np.median(acol[k[band]], 0) / np.maximum(np.median(col[band], 0), 1)
    if Pt.get("head_ratio"):                                                      # 이미 고른 비를 쓴다. 목 옆의 점이 조금만 옮겨져도 가장 가까운 점이 바뀌어 비가 0.63에서 0.72로 튀고 몸 전체가 밝아졌다
        print("목에서 잰 비 %s 대신 정해 둔 비 %s를 쓴다" % (np.round(ratio, 3).tolist(), Pt["head_ratio"])); ratio = np.array(Pt["head_ratio"])
    col = np.where(suit[..., None], col, col * ratio)                             # 몸 전체의 살빛을 목에서 잰 비로 머리에 맞춘다
    x = np.clip(d / Pt["neck_blend"], 0, 1); s = x * x * (3 - 2 * x)
    col = np.where((has & ~suit)[..., None], acol[k] * (1 - s[..., None]) + col * s[..., None], col)
    print("목에서 살빛을 머리에 맞춘 비: R %.3f, G %.3f, B %.3f (잰 화소 %d)" % (*ratio, band.sum()))
    if Pt.get("neck_even"):
        # 목의 색: 앞 그림에서 턱의 그늘과 머리카락 그늘이 구워진 어두운 살과, 머리카락에 가려 새로 채운 밝은 살이 목 옆에서 세로선으로 갈렸다(12-28, 사용자:
        # "머리를 목에 연결하는 방식 자체가 근본적으로 잘못됐어"). 목의 넓은 명암과 색은 턱선(머리의 그림)과 가슴 위쪽(몸의 그림) 사이를 몸의 겉에서 고르게 이은
        # 것으로 바꾸고, 힘줄과 빗장뼈의 잔결만 그림에서 남긴다
        NE = Pt["neck_even"]; ok = has & ~suit & ~arm_px; zc = NE["z"]; x = np.clip((Pd[..., 2] - zc[0]) / (zc[1] - zc[0]), 0, 1); t = np.where(ok, x * x * (3 - 2 * x), 0)
        rim = ok & (d < NE["rim"]); low0 = lambda im, m, sg: np.stack([nd.gaussian_filter(np.where(m, im[..., c], 0), sg) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(m.astype(float), sg), 1e-3)[..., None]
        rimc = np.median(acol[k[rim]], 0); src = np.where(rim[..., None], acol[k] * (1 - NE["rim_flat"]) + rimc * NE["rim_flat"], low0(col, ok, NE["sigma"]))    # 턱선의 색도 가운데 값 쪽으로 모은다(귀 밑의 머리카락 그늘 색)
        tgt = mesh_fill(V, T, tid, bary, src, np.where(rim, 1.0, np.where(ok & (t <= 0), 1.0, 0.0)))
        if NE.get("head_neck"):
            # 목의 색을 0.1.102의 목(도는 영상에서 옮긴 그림)에서 바로 읽는다. 턱선의 색만 이으면 턱 밑 그늘의 짙은 주황이 목 전체로 번져서, 얼굴과 목이 다른 사람처럼 갈라졌다(12-28)
            HN = NE["head_neck"]; tr = sk["tri"]; zt = sk["pos"][tr][..., 2]; tr = tr[(zt.max(1) > HN["z"][0] - 0.02) & (zt.min(1) < Pt["seam_top"] + 0.01) & (sk["pos"][tr][..., 1].min(1) > HN["front"])]
            g = np.linspace(0, 1, 13); bu, bv = np.meshgrid(g, g); m = bu + bv <= 1; w3 = np.stack([1 - bu[m] - bv[m], bu[m], bv[m]], 1); raw = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32)
            sp_, su_ = np.einsum("kj,tjc->tkc", w3, sk["pos"][tr]).reshape(-1, 3), np.einsum("kj,tjc->tkc", w3, sk["uv"][tr]).reshape(-1, 2); sc_ = raw[np.clip((su_[:, 1] * Ha).astype(int), 0, Ha - 1), np.clip((su_[:, 0] * Wa).astype(int), 0, Wa - 1)]
            need = ok & (Pd[..., 2] > HN["z"][0]); _, kk = cKDTree(sp_).query(Pd[need], k=HN["near"]); nc = np.zeros_like(tgt); nc[need] = np.median(sc_[kk], 1); nc = np.where(need[..., None], low0(nc, need, HN["sigma"]), tgt)
            mid = np.median(nc[need & (Pd[..., 2] > HN["z"][1]) & (Nn[..., 1] < -0.5)], 0); nc = np.where(need[..., None], mid * np.clip(nc / mid, 0.5, 2.0) ** (1 - HN["flat"]), nc)      # 머리카락의 그늘과 목 가운데의 짙은 홈은 0.1.102의 얼룩이라 버리고, 목의 가운데 색만 쓴다
            wn = np.clip((Pd[..., 2] - HN["z"][0]) / (HN["z"][1] - HN["z"][0]), 0, 1); wn = wn * wn * (3 - 2 * wn); bk = np.clip((Nn[..., 1] - HN["back"][0]) / (HN["back"][1] - HN["back"][0]), 0, 1); wn = (wn * (1 - bk * bk * (3 - 2 * bk)) * need)[..., None]
            tgt = tgt * (1 - wn) + nc * wn
            if HN.get("seam"):                                                       # 귀 뒤와 목 옆의 경계: 머리의 그림은 머리카락의 그늘로 어둡고 목은 밝아서 톱니 모양의 선이 보였다. 경계에서 seam(m) 안은 머리의 색에서 목의 색으로 서서히 넘어간다
                q = np.clip(d / HN["seam"], 0, 1); ws = (1 - q * q * (3 - 2 * q)) * np.clip((Nn[..., 1] + 0.6) / 0.4, 0, 1) * ok * (Nn[..., 2] > -0.5); near = np.where(ok[..., None], low0(acol[k], ok & (d < HN["seam"] * 1.5), 3), tgt)
                if HN.get("seam_floor"):                                             # 귓불 밑의 앞쪽: 머리의 그림에 머리카락의 그늘이 보라색과 갈색으로 구워져 있어서, 목에 얼룩으로 번졌다(12-28). 앞(front의 두 높이 사이에서 넘어감)에서는 목의 색조를 지키고 밝기도 min 밑으로 내리지 않는다
                    SF = HN["seam_floor"]; g = np.clip((-Pd[..., 1] - SF["front"][0]) / (SF["front"][1] - SF["front"][0]), 0, 1)[..., None]; g = g * g * (3 - 2 * g); near = near * (1 - g) + tgt * np.clip(near.mean(-1, keepdims=True) / np.maximum(tgt.mean(-1, keepdims=True), 1), SF["min"], 1) * g
                tgt = tgt * (1 - ws[..., None]) + near * ws[..., None]
            print("목의 색을 0.1.102의 목에서 읽음: 화소 %d, 가운데 색 (%.0f, %.0f, %.0f)" % ((wn > 0.5).sum(), *np.median(nc[wn[..., 0] > 0.5], 0)))
        seen = ok & (conf > 0.5); det = np.where(seen[..., None], np.clip(col / np.maximum(low0(col, seen, NE["sigma"]), 1), 1 - NE["detail"], 1 + NE["detail"]), 1.0)
        if NE.get("detail_top"): q = np.clip((Pd[..., 2] - NE["detail_top"][0]) / (NE["detail_top"][1] - NE["detail_top"][0]), 0, 1); det = 1 + (det - 1) * (1 - q * (1 - NE["detail_top"][2]))[..., None]      # 목의 위쪽에서는 앞 그림과 옆 그림이 만나는 선이 톱니처럼 남아서 잔결을 줄인다
        fe = np.clip(nd.gaussian_filter(seen.astype(float), 4) * 2 - 1, 0, 1)[..., None]; det = 1 + (det - 1) * fe
        col = col * (1 - t[..., None]) + tgt * det * t[..., None]; print("목의 넓은 색을 턱선과 가슴 사이에서 고르게 이음: 화소 %d, 턱선의 색 (%.0f, %.0f, %.0f)" % ((t > 0.5).sum(), *rimc))
    if Pt.get("no_spots"):
        # 작고 둥근 짙은 점(그림의 점과 주근깨): 사용자가 점을 원하지 않는다(12-26). 살의 어두운 작은 조각만 찾아 둘레의 색으로 덮는다. 배꼽과 주름은 크거나 길어서 남는다
        NS = Pt["no_spots"]; ok = has & ~nd.binary_dilation(suit, iterations=4) & (P[..., 2] > NS["z"][0]) & (P[..., 2] < NS["z"][1]); lu = nd.gaussian_filter(col.mean(-1), 0.8)
        r = NS["r"]; dk = np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r; bh = (nd.grey_closing(lu, footprint=dk) - lu) / np.maximum(nd.gaussian_filter(lu, 10), 1)
        lab, n = nd.label(nd.binary_erosion(ok, iterations=r + 1) & (bh > NS["rel"])); hit = np.zeros(n + 1, bool)
        for q, ob in enumerate(nd.find_objects(lab)):
            s1 = lab[ob] == q + 1
            if not 3 <= s1.sum() <= NS["max_px"]: continue
            p1 = P[ob][s1]; e1 = 4 * np.sqrt(np.maximum(np.linalg.eigvalsh(np.cov((p1 - p1.mean(0)).T)), 1e-12))[::-1]      # 텍스처가 늘어난 곳에서는 둥근 점도 길쭉하다: 몸 위의 크기(m)로 본다
            hit[q + 1] = e1[0] <= NS["mm"] / 1000 and e1[0] <= 2.6 * max(e1[1], 0.0008)
        sp = nd.binary_dilation(hit[lab], iterations=2); ws_ = (ok & ~sp).astype(float); fl = np.stack([nd.gaussian_filter(col[..., c] * ws_, 4) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(ws_, 4), 1e-3)[..., None]
        m1 = np.clip(nd.gaussian_filter(sp.astype(float), 1.0) * 1.6, 0, 1)[..., None] * ok[..., None]; col = col * (1 - m1) + fl * m1; print("작은 점 %d개를 둘레의 살빛으로 덮음" % hit.sum())
    if Pt.get("legs_even"):                                                          # 다리 안쪽의 살색: 앞 그림과 뒤 그림이 만나는 선(seam.py)
        import seam
        flesh = has & ~suit; old = col                                                # skin은 그림에서 보인 살만이다. 메운 살도 함께 고쳐야 그 경계가 남지 않는다
        if "inner" in Pt["legs_even"]: col = seam.inner_leg(Pt["legs_even"]["inner"], col, flesh & ~arm_px, skin & flesh & ~arm_px, tid, bary, T, V, P, Nn, mesh_fill)
        col = seam.level(Pt["legs_even"], col, flesh, suit, tid, bary, T, Tt, V, uv); col = seam.pad(col, old, has)
    if Pt.get("suit_navy"): import seam; col = seam.suit_navy(Pt["suit_navy"], col, suit)
    if Pt.get("hands"): col = hand_skin(Pt["hands"], col, P, has & arm_px & ~suit, bn, nm)
    if Pt.get("pad_last"):                                                           # 목의 색을 바꾼 뒤에 여백에 옛 색이 남아서, 이음매를 따라 밝은 점선이 보였다(12-28). 마지막 색으로 여백을 모두 다시 채운다
        nr = nd.distance_transform_edt(~has, return_distances=False, return_indices=True); col = col[nr[0], nr[1]]
    out_img = np.clip(col, 0, 255).astype(np.uint8)
    Image.fromarray(out_img).save(os.path.join(out, "limb.png"))
    print("살 %.0f%%, 수영복 %.0f%%, 그림에 없어 채운 곳 %.0f%%" % (100 * skin[has].mean(), 100 * suit[has].mean(), 100 * (conf[has] == 0).mean()))
    np.savez_compressed(os.path.join(out, "paint.npz"), suit=suit, skin=skin, conf=conf.astype(np.float32))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
