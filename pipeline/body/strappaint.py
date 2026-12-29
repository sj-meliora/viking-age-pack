"""strappaint.py: 어깨끈(목 뒤로 묶는 비키니 끈)을 팔을 내린 그림의 자리에 매끈한 띠로 다시 칠한다.

    python3 pipeline/body/strappaint.py <설정.json> <작업 폴더> <지금 몸 텍스처.png> <나갈 텍스처.png> [<지금 목의 빛 지도.png> <나갈 지도.png>] [--glb=<게임에 넣을 glb>]

몸의 그림은 T 자세의 그림에서 칠한다. 팔을 내리면 어깨의 살이 바깥으로 밀려서, 원본에서는 목 쪽으로 모이는 끈이 게임에서는 곧게 섰다(높이 1.40 m에서 원본 6.6 cm, 게임 9.7 cm).
끈의 폭이 텍스처의 대여섯 칸이라, 화소를 그대로 옮긴 가장자리는 톱니처럼 보였다(12-29). 게임의 인물은 늘 팔을 내리고 있으므로 팔을 내린 자세에서 자리를 정한다. --glb를 주면 게임에서 서 있는 자세를 그 glb에서 읽는다(standing).
- 가운데 선은 팔을 내린 앞 그림에서 잰 자리(설정의 at)를 몸의 겉면에 얹고, 승모근을 넘은 뒤에는 목을 돌아 뒷덜미로 잇는다(머리카락이 덮는 곳이다).
- 선에서의 거리로 칠하므로 가장자리가 매끈하다. 텍스처의 칸이 성긴 목 둘레에서는 칸의 크기만큼 더 부드럽게 한다. 옛 끈과 그 테두리는 둘레의 살빛으로 메운다.
- 각도별 빛 지도(neckturn.py)는 옛 끈의 짙은 색을 살로 여기고 밝혀 두어서, 끈을 옮기면 그 자리가 노랗게 빛난다. 넷째 인자 뒤에 지도와 나갈 지도를 주면 두 끈의 자리를 둘레의 값으로 메운다.
설정: shoulder_strap = {at: [[높이 z, 가운데에서의 거리 x], ...](m, 팔을 내린 자세), width_mm, soft_mm, old {z 옛 끈을 지우는 가장 낮은 높이(m), px 테두리까지 지우는 폭, x 옛 끈을 찾는 범위}, nape [y, z](목 뒤에서 만나는 자리), color 끈의 색(없으면 옛 끈의 가운데 값), twist {mm 꼬인 결의 간격, amount 밝기가 오르내리는 몫}}
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C


def geometry(cfg, out, N):
    """몸 텍스처의 칸마다 팔을 내린 자세의 자리(m)"""
    import head as HD
    from paint import raster, tri_uv
    from shape import Template
    tp = Template.of(cfg); dn = np.load(os.path.join(out, "down.npz")); hp = HD.head_parts(cfg, out); z = np.load(C.at(cfg["shape"]["template"]))
    tp.uv, tp.ft = z["uv"], z["ft"]; tp.f, tp.ft = tp.f[hp["limb_quads"]], tp.ft[hp["limb_quads"]]
    T, Tt = tri_uv(tp); uv = tp.uv * [N, N]; uv[:, 1] = N - uv[:, 1]; tid, bary, _ = raster(uv, Tt, N, N)
    return (bary[..., :, None] * dn["v"][T[np.maximum(tid, 0)]]).sum(2), tid >= 0


def standing(glb, N):
    """몸 텍스처의 칸마다 게임에서 서 있는 자세(idle의 평균)의 자리(m, 그림의 높이에 맞춘 것). 팔을 내린 몸(down.npz)과는 승모근에서 최대 5 mm 다르다. 굴곡과 뼈의 자리를 나중에 고쳤기 때문이다.
    끈은 폭이 8 mm라서 그 차이만으로도 꺾이고 톱니가 진다(12-29)"""
    import bodypaint as BP, judge as J
    gl = J.Glb(glb); W = gl.sample("idle")[1]; W = W[::max(1, len(W) // 12)]; p = next(p for p in gl.prims if p["name"] == "limb"); X = gl.skin(W, p).mean(0); X[:, 1] -= gl.head_rise(W); X = np.stack([X[:, 0], -X[:, 2], X[:, 1]], 1)
    prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    (r, c), k, w = BP.texels(uv, p["tri"], N); P = np.zeros((N, N, 3)); has = np.zeros((N, N), bool); P[r, c] = (X[p["tri"][k]] * w[..., None]).sum(1); has[r, c] = True
    return P, has


def resample(line, step=0.002):
    """선 위의 점을 같은 간격으로 놓는다"""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]; t = np.arange(0, s[-1], step)
    return np.stack([np.interp(t, s, line[:, k]) for k in range(3)], 1)


def path(P, has, S, sg):
    """끈의 가운데 선: 앞은 그림에서 잰 자리, 승모근을 넘으면 목을 돌아 뒷덜미까지"""
    at = np.array(S["at"], float); q = P[has]; q = q[(q[:, 0] * sg > -0.01) & (np.abs(q[:, 0]) < 0.14) & (q[:, 2] > at[0, 0] - 0.05)]; line = []
    for z in np.arange(at[0, 0], at[-1, 0] + 1e-6, 0.002):
        x = np.interp(z, at[:, 0], at[:, 1]) * sg; m = (np.abs(q[:, 0] - x) < 0.004) & (np.abs(q[:, 2] - z) < 0.004)
        if m.any(): line.append([x, np.percentile(q[m][:, 1], 20), z])
    line = line[:max(3, len(line) - 3)]                                          # 승모근의 등성이에서는 높이로 자리를 정할 수 없어서, 조금 아래에서부터 목을 돈다
    a, b = np.array(line[-1]), np.array([0.0, *S["nape"]]); c = np.array([0.0, (a[1] + b[1]) / 2])          # 목의 축을 도는 각도로 잇는다
    t0, t1 = np.arctan2(a[1] - c[1], a[0] * sg), np.pi / 2 + 0.25
    for t in np.linspace(t0, t1, 60)[4:]:
        k = (t - t0) / (t1 - t0); z = a[2] + (b[2] - a[2]) * k; d = np.stack([(q[:, 0] * sg) * np.cos(t) + (q[:, 1] - c[1]) * np.sin(t), (q[:, 0] * sg) * -np.sin(t) + (q[:, 1] - c[1]) * np.cos(t)], 1)
        m = (np.abs(d[:, 1]) < 0.004) & (np.abs(q[:, 2] - z) < 0.006) & (d[:, 0] > 0)
        if m.any(): line.append(q[m].mean(0))
    line = resample(np.array(line)); tree = cKDTree(q); ends = line[[0, -1]].copy()
    for s in (10, 6):                                                           # 팽팽한 끈처럼 완만하게 휘게 하고, 그때마다 살 위로 되돌린다
        line = nd.gaussian_filter1d(line, s, axis=0, mode="nearest"); line = q[tree.query(line)[1]]
    # 승모근의 등성이를 넘는 구간은 앞에서 보면 높이가 1 cm쯤만 변해서, 살을 따라 옆으로 2 mm만 흔들려도 끈에 턱이 진 것처럼 보인다(12-29). 옆 자리가 앞뒤 자리를 따라 고르게 변하게 한다. 높이를 따라 고르게 하면 끈이 목을 일찍 타고 올라가서 45도에서 턱이 진다
    rise = np.gradient(line[:, 2]) / (np.linalg.norm(np.gradient(line, axis=0), axis=1) + 1e-9); i0 = int(np.argmax((rise < 0.6) & (line[:, 2] > at[len(at) // 2, 0]))); i1 = int(np.argmax(line[:, 1] > S.get("ridge_end", 0.022)))
    if i1 > i0 + 3:
        part = line[i0:i1 + 1].copy(); y = np.linspace(part[0, 1], part[-1, 1], len(part)); x = np.interp(y, part[[0, -1], 1], part[[0, -1], 0]); part[:, 0], part[:, 2] = x, np.interp(y, np.maximum.accumulate(part[:, 1]), part[:, 2]); part[:, 1] = y
        for _ in range(3): part[1:-1, 2] = q[tree.query(part[1:-1], k=6)[1]][..., 2].mean(1)
        line[i0:i1 + 1] = part; line = nd.gaussian_filter1d(line, 3, axis=0, mode="nearest"); line = q[tree.query(line, k=6)[1]].mean(1)
    return nd.gaussian_filter1d(np.vstack([ends[:1], line, ends[1:]]), 2, axis=0, mode="nearest")


def even_map(src, dest, marks, has, reach):
    """빛 지도의 층마다 끈의 자리(marks)와 그 둘레 reach칸을 둘레의 살에서 잰 값으로 메운다"""
    m = np.asarray(Image.open(src).convert("RGB")).astype(float); s = m.shape[1]; k = len(has) // s; cut = lambda q: q.reshape(s, k, s, k).max((1, 3)); skin = cut(has); bad = nd.binary_dilation(cut(marks), iterations=reach) & skin; ok = (skin & ~bad).astype(float)
    for i in range(len(m) // s):
        lay = m[i * s:(i + 1) * s]; todo = bad.copy()
        for sg in (2, 4, 8, 16):
            g = nd.gaussian_filter(ok, sg); use = todo & (g > 0.05); lay[use] = (np.stack([nd.gaussian_filter(lay[..., c] * ok, sg) for c in range(3)], -1) / np.maximum(g, 1e-6)[..., None])[use]; todo &= ~use
        edge = nd.distance_transform_edt(~skin, return_indices=True); rim = ~skin & (edge[0] <= 4); near = bad[edge[1][0], edge[1][1]] & rim; lay[near] = lay[edge[1][0][near], edge[1][1][near]]
    Image.fromarray(m.round().clip(0, 255).astype(np.uint8)).save(dest); print("빛 지도 %s: 층마다 %d칸을 메움" % (dest, bad.sum()))


def main(cfg_path, out, src, dest, light=None, light_dest=None, glb=None):
    cfg = C.config(cfg_path); S = cfg["shoulder_strap"]; im = np.asarray(Image.open(src)).astype(float); a = im[..., :3].copy(); N = len(a); P, has = standing(glb, N) if glb else geometry(cfg, out, N)
    navy = has & (a[..., 2] > a[..., 0] * 1.02) & (a.mean(-1) < 135); O = S["old"]; up = has & (P[..., 2] > O["z"]) & (np.abs(P[..., 0]) < O["x"])
    ink = np.median(a[navy & up & (nd.distance_transform_edt(navy) > 1.5)], 0); hw = S["width_mm"] / 2000; cell = np.maximum(*[np.linalg.norm(np.gradient(P, axis=k), axis=-1) for k in (0, 1)]); cell = np.where(has & (cell < 0.006), cell, 0); soft = np.maximum(S["soft_mm"] / 1000, 1.6 * nd.maximum_filter(cell, 5)); dist = np.full((N, N), 9.0); along = np.zeros((N, N)); side = np.zeros((N, N)); ink = np.array(S.get("color", ink), float)
    for sg in (1, -1):
        line = path(P, has, S, sg); seg = np.linspace(0, len(line) - 1, len(line) * 8); fine = np.stack([np.interp(seg, np.arange(len(line)), line[:, k]) for k in range(3)], 1)
        m = has & (P[..., 2] > S["at"][0][0] - 0.02) & (P[..., 0] * sg > -0.012); d, i = cKDTree(fine).query(P[m]); way = np.gradient(fine, axis=0); way /= np.linalg.norm(way, axis=1)[:, None] + 1e-12; run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))]; mine = d < dist[m]; k = np.nonzero(m); k = (k[0][mine], k[1][mine]); across = np.cross(way[i], [0, 1.0, 0]); along[k] = run[i][mine]; side[k] = (((P[m] - fine[i]) * across).sum(1) / hw)[mine]; dist[m] = np.minimum(dist[m], d); print("끈 %s: 앞 %s, 넘는 곳 %s, 뒷덜미 %s" % ("LR"[sg < 0], line[0].round(3), line[len(line) // 2].round(3), line[-1].round(3)))
    new = np.clip((hw + soft / 2 - dist) / soft, 0, 1); old = nd.binary_dilation(navy & up, iterations=O["px"]) & up
    low = has & (P[..., 2] > S["at"][0][0] + .0075) & ~up & (dist < .018); old |= nd.binary_dilation(navy & low, iterations=O["px"]) & low                                             # 옛 끈과 새 끈이 몇 mm만 어긋나면 지우는 높이(old.z) 바로 밑에 옛 가장자리가 작은 턱으로 남았다(12-29). 매듭 위까지는 새 끈의 둘레만 더 지운다
    # 옛 끈을 살로: 바깥의 살빛을 거리로 가중해 메운다. 그늘진 넓은 명암은 둘레의 것이 그대로 이어진다
    ok = has & ~old & ~navy; fill = a.copy(); w = np.zeros((N, N)); acc = np.zeros((N, N, 3))
    for s in (3, 6, 12, 24):
        g = nd.gaussian_filter(ok.astype(float), s); c = np.stack([nd.gaussian_filter(a[..., k] * ok, s) for k in range(3)], -1); use = (g > 0.02) & (w == 0); acc[use] = c[use] / g[use][..., None]; w[use] = 1
    fill[old & (w > 0)] = acc[old & (w > 0)]
    r = np.clip(dist / hw, 0, 1); shade = 0.82 + 0.36 * np.sqrt(np.clip(1 - r * r, 0, 1)); tw = S.get("twist", {"mm": 6, "amount": 0}); shade = shade * (1 + tw["amount"] * np.sin(2 * np.pi * (along * 1000 / tw["mm"] + side * 0.35))); col = ink * shade[..., None]; under = 1 - S.get("shadow", 0.12) * np.clip(1 - (dist - hw) / 0.004, 0, 1) * (dist > hw)       # 끈의 둥근 면과, 살에 지는 옅은 그늘
    got = fill * under[..., None] * (1 - new[..., None]) + col * new[..., None]; got[~has] = a[~has]
    near = nd.distance_transform_edt(~has, return_indices=True)[1]; far = nd.distance_transform_edt(~has); rim = ~has & (far > 0) & (far <= 8); touched = nd.binary_dilation((np.abs(got - a).max(-1) > 0.5), iterations=8) & rim; got[touched] = got[near[0][touched], near[1][touched]]
    res = im.copy(); res[..., :3] = got; Image.fromarray(np.clip(res, 0, 255).round().astype(np.uint8)).save(dest);
    if light: even_map(light, light_dest, old | (new > 0.5), has, S.get("map_reach", 3))
    print("저장 %s: 새 끈 %d칸, 메운 옛 끈 %d칸, 끈의 색 %s, 투명도 층 %s" % (dest, (new > 0.5).sum(), old.sum(), ink.round(), im.shape[2] == 4))


if __name__ == "__main__": a = [v for v in sys.argv[1:] if not v.startswith("--glb=")]; main(*a[:6], glb=next((v[6:] for v in sys.argv if v.startswith("--glb=")), None))
