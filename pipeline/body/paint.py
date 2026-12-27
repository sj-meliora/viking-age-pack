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
        if view == "left":                                                        # 카메라 쪽 팔이 그림에서 가리는 곳(조금 넓혀서)은 팔이 아닌 살에 쓰지 않는다
            near = arm_t & ((Vm[T][:, :, 0].mean(1)) > 0)
            cover = raster(P2, T[near], W, H)[0] >= 0; cover = nd.binary_dilation(cover, iterations=Pt["arm_px"])
            seen &= ~cover[yi, xi] | arm_px
            seen &= ~arm_px                                                       # 팔은 옆 그림에서 끝만 보인다(카메라 쪽으로 뻗었다). 팔은 앞과 뒤 그림으로만 칠한다
            thin = (img.mean(-1) < Pt["suit_lum"]) & (img[..., 2] > img[..., 0]); thin &= ~nd.binary_opening(thin, iterations=Pt["string_px"])
            seen &= ~nd.binary_dilation(thin, iterations=2)[yi, xi]              # 옆 그림의 늘어진 끈은 몸에 칠하지 않는다
        if mirror: seen &= P[..., 0] < 0
        elif view == "left": seen &= P[..., 0] > 0
        facing = np.clip(-(Nm @ vd), 0, 1) ** Pt["facing_pow"]
        col = np.stack([nd.map_coordinates(img[..., c], [q[..., 1] - 0.5, q[..., 0] - 0.5], order=1, mode="nearest") for c in range(3)], -1)
        navy = (col.mean(-1) < Pt["suit_lum"]) & (col[..., 2] > col[..., 0])
        if view == "left":                                                        # 옆 그림의 수영복 앞판은 비스듬히 비쳐서 엉덩이 옆의 살에 얹혔다(앞 그림은 살로 본다)
            seen &= ~(navy & (fb_skin > facing * Pt["side_suit_yield"]))          # 앞이나 뒤 그림이 그 자리를 옆 그림보다 정면으로 보면서 살로 볼 때만 뺀다
        wv = np.where(seen, facing, 0.0)
        if view in ("front", "back"): fb_skin = np.maximum(fb_skin, np.where(navy, 0.0, wv))
        acc += col * wv[..., None]; wsum += wv
        wn = wv * navy; accn += col * wn[..., None]; wn_sum += wn                  # 그림마다 수영복으로 본 몫을 따로 모은다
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
        col = np.where(suit[..., None], accn / np.maximum(wn_sum, 1e-9)[..., None], (acc - accn) / np.maximum(ws, 1e-9)[..., None])   # 수영복은 수영복으로 본 색만, 살은 살로 본 색만 섞는다
        conf = np.clip(np.where(suit, wn_sum, ws) / Pt["sure"], 0, 1); skin = has & ~suit & (ws > 0); lum = col.mean(-1)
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
    # 그림에 없는 곳은 살빛으로 채운다 (수영복 화소는 채우는 데 쓰지 않는다). 짙은 그늘의 화소는 덜 믿는다: 겨드랑이와 윗도리 옆의 그늘이 채운 곳으로 번졌다
    fillw = np.where(skin, conf, 0) ** 0.5 * np.clip(col.mean(-1) / mid, 0, 1) ** Pt["fill_dark_pow"]
    filled = push_pull(np.where(skin[..., None], col, 0), fillw)
    col = np.where((conf[..., None] > 0) & (suit[..., None] | skin[..., None]), col * conf[..., None] + filled * (1 - conf[..., None]), filled)
    if SV:
        sok = (suit & (wn_sum > 0)).astype(float); scol = push_pull(np.where(sok[..., None] > 0, accn / np.maximum(wn_sum, 1e-9)[..., None], 0), sok)
        col = np.where(suit[..., None], np.where((wn_sum > 0)[..., None], accn / np.maximum(wn_sum, 1e-9)[..., None], scol), col)
    else: col = np.where(suit[..., None], np.where(wsum[..., None] > 0, acc / np.maximum(wsum, 1e-9)[..., None], col), col)
    # 목의 경계: 머리의 살빛(0.1.102의 살 아틀라스)으로 잇는다. 경계 안쪽 한 칸(살 밑에 깔리는 곳)은 아틀라스의 색 그대로다
    sk = hp["parts"]["skin"]; kt = sk["tri"][hp["skin_keep"]]; kv = np.unique(kt); kv = kv[(sk["pos"][kv, 2] < Pt["seam_top"])]
    atlas = np.asarray(Image.open(C.at(cfg["head_reuse"]["atlas"])).convert("RGB"), np.float32); Ha, Wa = atlas.shape[:2]
    atlas = np.stack([nd.gaussian_filter(atlas[..., c], Pt["atlas_blur"]) for c in range(3)], -1)
    suv = sk["uv"][kv]; acol = atlas[np.clip((suv[:, 1] * Ha).astype(int), 0, Ha - 1), np.clip((suv[:, 0] * Wa).astype(int), 0, Wa - 1)]
    d, k = cKDTree(sk["pos"][kv]).query(Pd.reshape(-1, 3)); d = d.reshape(N, N); k = k.reshape(N, N)
    band = has & skin & (d < Pt["neck_blend"]) & (d > Pt["neck_blend"] * 0.4)
    band &= Nn[..., 1] < -Pt["ratio_front"]                                       # 목의 앞쪽에서만 잰다: 0.1.102의 목덜미는 머리카락 밑이라 아틀라스가 어둡고 노랗다
    ratio = np.median(acol[k[band]], 0) / np.maximum(np.median(col[band], 0), 1)
    col = np.where(suit[..., None], col, col * ratio)                             # 몸 전체의 살빛을 목에서 잰 비로 머리에 맞춘다
    x = np.clip(d / Pt["neck_blend"], 0, 1); s = x * x * (3 - 2 * x)
    col = np.where((has & ~suit)[..., None], acol[k] * (1 - s[..., None]) + col * s[..., None], col)
    print("목에서 살빛을 머리에 맞춘 비: R %.3f, G %.3f, B %.3f (잰 화소 %d)" % (*ratio, band.sum()))
    out_img = np.clip(col, 0, 255).astype(np.uint8)
    Image.fromarray(out_img).save(os.path.join(out, "limb.png"))
    print("살 %.0f%%, 수영복 %.0f%%, 그림에 없어 채운 곳 %.0f%%" % (100 * skin[has].mean(), 100 * suit[has].mean(), 100 * (conf[has] == 0).mean()))
    np.savez_compressed(os.path.join(out, "paint.npz"), suit=suit, skin=skin, conf=conf.astype(np.float32))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
